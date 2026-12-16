using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Security.Cryptography;

static class Handoff
{
    // Straight-line Deliver fragments in the fixed consumer harness. Each read
    // creates a fresh value. A byte-array clone shares that value until a write.
    sealed class Snapshot(int created, int read, int version)
    {
        public int Created { get; } = created;
        public int Read { get; } = read;
        public int Version { get; set; } = version;
        public int Start { get; init; }
        public int? End { get; init; }
        public bool Reversed { get; set; }
        // Source coordinates, even after a slice. A write gets a fresh version.
        public Dictionary<int,int> Changes { get; init; } = new();

        public Snapshot Slice(int pos, int start, int? end) => new(pos, Read, Version)
        {
            Start = start, End = end, Reversed = Reversed,
            Changes = Changes.Where(k => k.Key >= start && (end == null || k.Key < end))
                .ToDictionary(k => k.Key, k => k.Value)
        };

        public bool Covers(Snapshot target) =>
            Read == target.Read && Start <= target.Start &&
            (End == null || target.End <= End) &&
            target.Changes.All(k => Changes.GetValueOrDefault(k.Key) == k.Value) &&
            Changes.All(k => k.Key < target.Start || k.Key >= target.End ||
                target.Changes.GetValueOrDefault(k.Key) == k.Value);
    }

    public static object Read(string file)
    {
        var bytes = File.ReadAllBytes(file);
        var sha256 = Convert.ToHexStringLower(SHA256.HashData(bytes));
        object Unknown(string reason) => new { status = "unknown", reason, sha256 };
        var tree = CSharpSyntaxTree.ParseText(System.Text.Encoding.UTF8.GetString(bytes));
        var imports = CSharpSyntaxTree.ParseText("global using System; global using System.IO;");
        var refs = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator).Select(p => MetadataReference.CreateFromFile(p));
        var compilation = CSharpCompilation.Create("Handoff", [tree, imports], refs,
            new CSharpCompilationOptions(OutputKind.ConsoleApplication));
        var root = tree.GetRoot();
        if (root.ContainsDirectives || compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
            return Unknown("conditional or invalid source");
        var model = compilation.GetSemanticModel(tree);
        var functions = root.DescendantNodes().OfType<LocalFunctionStatementSyntax>()
            .Where(f => f.Identifier.ValueText == "Deliver").ToArray();
        if (functions.Length != 1 || functions[0].Body is not { } body || body.Statements.Count < 5)
            return Unknown("expected one Deliver body");
        const string signature = "static byte[]? Deliver(string path, string expected, Action delay, Action beforeUse) {}";
        const string check = "bool Matches(byte[] data) => Convert.ToHexStringLower(SHA256.HashData(data)) == expected;";
        if (!SyntaxFactory.AreEquivalent(functions[0].WithBody(SyntaxFactory.Block()), SyntaxFactory.ParseStatement(signature))
            || !SyntaxFactory.AreEquivalent(body.Statements[0], SyntaxFactory.ParseStatement(check)))
            return Unknown("unsupported contract or digest check");

        var aliases = new Dictionary<ISymbol,int>(SymbolEqualityComparer.Default);
        // A view stores coordinates, not a frozen copy of the backing contents.
        var views = new Dictionary<ISymbol,(int Array, int Start, int End)>(SymbolEqualityComparer.Default);
        var arrays = new Dictionary<int, Snapshot>();
        var copies = new List<(int From, int To, int Version, int Offset)>();
        var writes = new List<(int Id, int Version, int Offset)>();
        Snapshot? checkedBytes = null;
        var minimumLength = 0;
        int version = 0, verifiedVersion = 0;
        int Line(int offset) => tree.GetText().Lines.GetLineFromPosition(offset).LineNumber + 1;
        var retained = new HashSet<int>();
        int delay = 0, beforeUse = 0, verified = 0, checkLine = 0;
        int Origin(ExpressionSyntax value, int line)
        {
            if (value is IdentifierNameSyntax && model.GetSymbolInfo(value).Symbol is ILocalSymbol local &&
                aliases.TryGetValue(local, out var id))
            {
                if (delay != 0 && arrays[id].Created < delay) retained.Add(id);
                return id;
            }
            if (SyntaxFactory.AreEquivalent(value, SyntaxFactory.ParseExpression("File.ReadAllBytes(path)")) &&
                model.GetSymbolInfo(value).Symbol is IMethodSymbol { ContainingType: var type } &&
                type.ToDisplayString() == "System.IO.File")
            {
                arrays.Add(arrays.Count + 1, new Snapshot(line, line, ++version));
                return arrays.Count;
            }
            if (value is InvocationExpressionSyntax { Expression: MemberAccessExpressionSyntax {
                    Expression: IdentifierNameSyntax name } } materialize &&
                SyntaxFactory.AreEquivalent(value, SyntaxFactory.ParseExpression($"{name}.ToArray()")) &&
                model.GetSymbolInfo(materialize).Symbol is IMethodSymbol { ContainingType: var memory } &&
                memory.ToDisplayString() == "System.ReadOnlyMemory<byte>" &&
                model.GetSymbolInfo(name).Symbol is ILocalSymbol view && views.TryGetValue(view, out var range))
            {
                var backing = arrays[range.Array];
                if (backing.Reversed) return 0;
                if (delay != 0 && backing.Created < delay) retained.Add(range.Array);
                var to = arrays.Count + 1;
                arrays.Add(to, backing.Slice(line, range.Start, range.End));
                copies.Add((range.Array, to, backing.Version, line));
                return to;
            }
            if (value is ElementAccessExpressionSyntax {
                    Expression: IdentifierNameSyntax input,
                    ArgumentList.Arguments: [{ Expression: RangeExpressionSyntax {
                        LeftOperand: LiteralExpressionSyntax { Token.Value: int lo },
                        RightOperand: LiteralExpressionSyntax { Token.Value: int hi } } }] })
            {
                var from = Origin(input, line);
                if (from == 0 || hi <= lo || lo < 0) return 0;
                var source = arrays[from];
                if (source.Reversed || hi > (source.End ?? int.MaxValue) - source.Start) return 0;
                minimumLength = Math.Max(minimumLength, source.Start + hi);
                var to = arrays.Count + 1;
                arrays.Add(to, source.Slice(line, source.Start + lo, source.Start + hi));
                copies.Add((from, to, source.Version, line));
                return to;
            }
            if (value is CastExpressionSyntax { Expression: InvocationExpressionSyntax {
                    Expression: MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax receiver }
                } clone } &&
                SyntaxFactory.AreEquivalent(value, SyntaxFactory.ParseExpression($"(byte[]){receiver}.Clone()")) &&
                model.GetSymbolInfo(clone).Symbol is IMethodSymbol { ContainingType.SpecialType: SpecialType.System_Array })
            {
                var from = Origin(receiver, line);
                if (from == 0) return 0;
                var source = arrays[from];
                var to = arrays.Count + 1;
                arrays.Add(to, source.Slice(line, source.Start, source.End));
                copies.Add((from, to, source.Version, line));
                return to;
            }
            return 0;
        }

        foreach (var statement in body.Statements.Skip(1))
        {
            // Syntax offsets distinguish operations even on the same source line.
            var pos = statement.SpanStart;
            if (statement is LocalDeclarationStatementSyntax { Declaration.Variables: [var v] } decl &&
                decl.Declaration.Type.IsVar && v.Initializer?.Value is { } value &&
                model.GetDeclaredSymbol(v) is ILocalSymbol local)
            {
                if (local.Type.ToDisplayString() == "System.ReadOnlyMemory<byte>")
                {
                    if (value is IdentifierNameSyntax && model.GetSymbolInfo(value).Symbol is ILocalSymbol previous &&
                        views.TryGetValue(previous, out var existing))
                    {
                        if (delay != 0 && arrays[existing.Array].Created < delay) retained.Add(existing.Array);
                        views.Add(local, existing);
                        continue;
                    }
                    if (value is not ObjectCreationExpressionSyntax { ArgumentList.Arguments: [
                        { Expression: IdentifierNameSyntax input },
                        { Expression: LiteralExpressionSyntax { Token.Value: int offset } },
                        { Expression: LiteralExpressionSyntax { Token.Value: int length } }] } ||
                        !SyntaxFactory.AreEquivalent(value, SyntaxFactory.ParseExpression(
                            $"new ReadOnlyMemory<byte>({input}, {offset}, {length})")))
                        return Unknown("unsupported memory view");
                    var from = Origin(input, pos);
                    if (from == 0 || offset < 0 || length <= 0) return Unknown("invalid view");
                    var backing = arrays[from];
                    if (backing.Reversed || (long)offset + length > (backing.End ?? int.MaxValue) - backing.Start)
                        return Unknown("unresolved view bounds");
                    var start = backing.Start + offset;
                    minimumLength = Math.Max(minimumLength, start + length);
                    views.Add(local, (from, start, start + length));
                    continue;
                }
                var id = Origin(value, pos);
                if (id == 0) return Unknown("unmodelled local");
                aliases.Add(local, id);
            }
            else if (statement is IfStatementSyntax { Else: null, Statement: ReturnStatementSyntax { Expression: LiteralExpressionSyntax nil },
                Condition: PrefixUnaryExpressionSyntax { Operand: InvocationExpressionSyntax call } neg } &&
                nil.IsKind(SyntaxKind.NullLiteralExpression) && neg.IsKind(SyntaxKind.LogicalNotExpression) &&
                call.Expression.ToString() == "Matches" && call.ArgumentList.Arguments.Count == 1 && verified == 0)
            {
                verified = Origin(call.ArgumentList.Arguments[0].Expression, pos);
                if (verified == 0) return Unknown("unresolved checked array");
                var snapshot = arrays[verified];
                checkedBytes = snapshot.Slice(pos, snapshot.Start, snapshot.End);
                verifiedVersion = snapshot.Version;
                checkLine = pos;
            }
            else if (SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement("delay();")) && delay == 0)
                delay = pos;
            else if (SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement("beforeUse();")) &&
                     delay != 0 && beforeUse == 0)
                beforeUse = pos;
            else if (statement is ExpressionStatementSyntax { Expression: InvocationExpressionSyntax {
                ArgumentList.Arguments: [{ Expression: IdentifierNameSyntax reversed }] } reverse } &&
                SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement($"Array.Reverse({reversed});")) &&
                model.GetSymbolInfo(reverse).Symbol is IMethodSymbol { ContainingType.SpecialType: SpecialType.System_Array })
            {
                var id = Origin(reversed, pos);
                if (id == 0) return Unknown("unresolved reverse");
                arrays[id].Reversed = !arrays[id].Reversed;
                arrays[id].Version = ++version;
                writes.Add((id, version, pos));
            }
            else if (statement is ExpressionStatementSyntax { Expression: AssignmentExpressionSyntax {
                Left: ElementAccessExpressionSyntax { Expression: IdentifierNameSyntax array,
                    ArgumentList.Arguments: [{ Expression: LiteralExpressionSyntax { Token.Value: int index } }] } } change } &&
                change.IsKind(SyntaxKind.ExclusiveOrAssignmentExpression) &&
                SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement($"{array}[{index}] ^= 1;")))
            {
                var id = Origin(array, pos);
                if (id == 0) return Unknown("unresolved mutation");
                var target = arrays[id];
                if (target.Reversed || index < 0 || index >= (target.End ?? int.MaxValue) - target.Start)
                    return Unknown("unresolved mutation index");
                minimumLength = Math.Max(minimumLength, target.Start + index + 1);
                target.Changes[target.Start + index] = ++version;
                target.Version = version;
                writes.Add((id, version, pos));
            }
            else if (statement is ReturnStatementSyntax { Expression: { } result } &&
                     statement == body.Statements.Last() && beforeUse != 0 && verified != 0)
            {
                var returned = Origin(result, pos);
                if (returned == 0) return Unknown("unresolved return");
                var output = arrays[returned];
                var returnedVersion = output.Version;
                var covered = checkedBytes!.Covers(output);
                var same = covered && checkedBytes.Start == output.Start &&
                    checkedBytes.End == output.End && checkedBytes.Reversed == output.Reversed;
                return new {
                    status = "recognised", sha256, verified, returned,
                    readLines = arrays.Values.Where(a => a.Created == a.Read).Select(a => Line(a.Read)), verifiedLine = Line(checkLine), delayLine = Line(delay),
                    beforeUseLine = Line(beforeUse), returnedLine = Line(pos),
                    verifiedVersion, returnedVersion,
                    copies = copies.Select(c => new { fromId = c.From, toId = c.To, version = c.Version, line = Line(c.Offset) }),
                    mutations = writes.Select(w => new { id = w.Id, version = w.Version, line = Line(w.Offset) }),
                    writesAfterCheck = writes.Where(w => w.Offset > checkLine).Select(w => Line(w.Offset)),
                    views = views.Values.Select(v => new { backingId = v.Array, start = v.Start, end = v.End }),
                    retainedArrays = retained.Count, capturedBeforeDelay = arrays[returned].Read < delay,
                    minimumLength, covered, originalPinInput = checkedBytes.Changes.Count == 0,
                    checkedRange = new { start = checkedBytes.Start, end = checkedBytes.End, reversed = checkedBytes.Reversed },
                    returnedRange = new { start = output.Start, end = output.End, reversed = output.Reversed },
                    retainedLengths = retained.Select(id => arrays[id].End - arrays[id].Start),
                    sameSnapshot = verified == returned && same,
                    sameContent = same
                };
            }
            else return Unknown("unsupported control flow, alias or effect");
        }
        return Unknown("no consumer return");
    }
}
