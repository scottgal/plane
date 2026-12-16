using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Security.Cryptography;

static class Handoff
{
    // Straight-line Deliver fragments in the fixed consumer harness. Each read
    // produces a new origin. Local copies point at that origin, including writes.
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
        var reads = new List<int>();
        var retained = new HashSet<int>();
        var writes = new List<int>();
        int delay = 0, beforeUse = 0, verified = 0, checkLine = 0;
        int Origin(ExpressionSyntax value, int line)
        {
            if (value is IdentifierNameSyntax && model.GetSymbolInfo(value).Symbol is ILocalSymbol local &&
                aliases.TryGetValue(local, out var id))
            {
                if (delay != 0 && reads[id - 1] < delay) retained.Add(id);
                return id;
            }
            if (SyntaxFactory.AreEquivalent(value, SyntaxFactory.ParseExpression("File.ReadAllBytes(path)")) &&
                model.GetSymbolInfo(value).Symbol is IMethodSymbol { ContainingType: var type } &&
                type.ToDisplayString() == "System.IO.File")
            {
                reads.Add(line);
                return reads.Count;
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
                checkLine = pos;
            }
            else if (SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement("delay();")) && delay == 0)
                delay = pos;
            else if (SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement("beforeUse();")) &&
                     delay != 0 && beforeUse == 0)
                beforeUse = pos;
            else if (statement is ExpressionStatementSyntax { Expression: AssignmentExpressionSyntax {
                Left: ElementAccessExpressionSyntax { Expression: IdentifierNameSyntax array } } change } &&
                change.IsKind(SyntaxKind.ExclusiveOrAssignmentExpression) &&
                SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement($"{array}[0] ^= 1;")))
            {
                var id = Origin(array, pos);
                if (id == 0 || verified == 0) return Unknown("unresolved mutation");
                if (id == verified) writes.Add(pos);
            }
            else if (statement is ReturnStatementSyntax { Expression: { } result } &&
                     statement == body.Statements.Last() && beforeUse != 0 && verified != 0)
            {
                var returned = Origin(result, pos);
                if (returned == 0) return Unknown("unresolved return");
                int Line(int offset) => tree.GetText().Lines.GetLineFromPosition(offset).LineNumber + 1;
                return new {
                    status = "recognised", sha256, verified, returned,
                    readLines = reads.Select(Line), verifiedLine = Line(checkLine), delayLine = Line(delay),
                    beforeUseLine = Line(beforeUse), returnedLine = Line(pos),
                    writesAfterCheck = writes.Select(Line), retainedArrays = retained.Count,
                    capturedBeforeDelay = reads[returned - 1] < delay,
                    sameSnapshot = verified == returned && writes.Count == 0
                };
            }
            else return Unknown("unsupported control flow, alias or effect");
        }
        return Unknown("no consumer return");
    }
}
