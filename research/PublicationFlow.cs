using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.FlowAnalysis;
using Microsoft.CodeAnalysis.Operations;
using System.Security.Cryptography;

static class PublicationFlow
{
    // Normal successors only. Restrict analysis to Plane Fetch's local function and
    // its one data move. The second move publishes cache metadata.
    public static object Read(string path)
    {
        var bytes = File.ReadAllBytes(path);
        var sha256 = Convert.ToHexStringLower(SHA256.HashData(bytes));
        object Unknown(string reason) => new { status = "unknown", reason, sha256 };
        var tree = CSharpSyntaxTree.ParseText(System.Text.Encoding.UTF8.GetString(bytes));
        var root = tree.GetRoot();
        if (root.ContainsDirectives || tree.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
            return Unknown("conditional or invalid caller");
        var imports = CSharpSyntaxTree.ParseText("""
            global using System;
            global using System.IO;
            global using System.Net.Http;
            global using System.Threading;
            global using System.Threading.Tasks;
            global using System.Linq;
            global using System.Collections.Generic;
            static class Connection { public static bool Allow(bool a,int b,long c,bool d) => true; }
            static class Download {
                public const int Limit = 10485760;
                public static bool CanPublish(bool a,int b,long c,bool d) => true;
                public static Task<(bool,int,string)> StageAsync(Stream a,Stream b,CancellationToken c) => throw new Exception();
            }
            """);
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator).Select(p => MetadataReference.CreateFromFile(p));
        var compilation = CSharpCompilation.Create("Caller", [tree, imports], references,
            new CSharpCompilationOptions(OutputKind.ConsoleApplication));
        var model = compilation.GetSemanticModel(tree);
        var functions = root.DescendantNodes().OfType<LocalFunctionStatementSyntax>()
            .Where(f => f.Identifier.ValueText == "FetchAsync").ToArray();
        if (functions.Length != 1 || model.GetDeclaredSymbol(functions[0]) is not IMethodSymbol function ||
            ControlFlowGraph.Create(root, model) is not { } top)
            return Unknown("expected a top-level FetchAsync local function");
        var graph = top.GetLocalFunctionControlFlowGraph(function);
        var calls = functions[0].DescendantNodes().OfType<InvocationExpressionSyntax>().ToArray();
        var gates = calls.Where(c => c.Expression.ToString() is "Connection.Allow" or "Download.CanPublish").ToArray();
        var moves = calls.Where(c => model.GetSymbolInfo(c).Symbol is IMethodSymbol
            { Name:"Move", ContainingType:var type } && type.ToDisplayString() == "System.IO.File").ToArray();
        var targets = moves.Where(c => c.ArgumentList.Arguments[1].Expression.ToString() == "target").ToArray();
        if (gates.Length != 1 || targets.Length != 1 || moves.Length != 2 ||
            moves.Count(c => c.ArgumentList.Arguments[1].Expression.ToString() == "meta") != 1)
            return Unknown("expected one decision, one data move and one metadata move");
        var gate = gates[0];
        var move = targets[0];
        if (move.ArgumentList.Arguments[0].Expression.ToString() != "stage" ||
            move.Parent is not ExpressionStatementSyntax)
            return Unknown("unexpected data move");
        bool Contains(IOperation? op, SyntaxNode node) => op != null && op.Syntax.Span.Contains(node.Span);
        BasicBlock? Locate(SyntaxNode node) => graph.Blocks.FirstOrDefault(b =>
            b.Operations.Any(o => Contains(o, node)) || Contains(b.BranchValue, node));
        var test = Locate(gate);
        var write = Locate(move);
        if (test == null || write == null) return Unknown("unresolved control flow");
        if (model.GetSymbolInfo(gate).Symbol is not IMethodSymbol { ReturnType.SpecialType: SpecialType.System_Boolean })
            return Unknown("unbound decision");
        var conditional = test.ConditionKind != ControlFlowConditionKind.None &&
            test.BranchValue?.Syntax.Span == gate.Span;
        var ignored = gate.Parent is ExpressionStatementSyntax;
        if (!conditional && !ignored)
            return Unknown($"unsupported decision use {test.ConditionKind}: {test.BranchValue?.Syntax}");
        var stages = calls.Where(c => c.Expression.ToString() == "Download.StageAsync").ToArray();
        if (stages.Length != 1 || Locate(stages[0]) is not { } start ||
            move.SpanStart < stages[0].SpanStart ||
            move.Ancestors().OfType<FinallyClauseSyntax>().Any() ||
            functions[0].DescendantNodes().Any(n => n is GotoStatementSyntax))
            return Unknown("unsupported staging boundary");
        var preserved = StagingPath(stages[0], move);
        if (preserved == null) return Unknown("unrecognised staging path or intervening effect");
        // From a normal staging return follow both possible gate values. A move
        // before the gate is unconditional. Ternaries inside a return cannot publish.
        bool? Reaches(bool allowed)
        {
            var visited = new HashSet<int>();
            BasicBlock? block = start;
            while (block != null && visited.Add(block.Ordinal))
            {
                if (block == write) return true;
                if (block.Kind == BasicBlockKind.Exit) return false;
                if (block == test && conditional)
                {
                    var jump = allowed == (block.ConditionKind == ControlFlowConditionKind.WhenTrue);
                    block = (jump ? block.ConditionalSuccessor : block.FallThroughSuccessor)?.Destination;
                    continue;
                }
                if (block.BranchValue?.Syntax.AncestorsAndSelf().OfType<ReturnStatementSyntax>().Any() == true)
                    return false;
                if (block.ConditionKind != ControlFlowConditionKind.None) return null;
                block = block.FallThroughSuccessor?.Destination;
            }
            return null;
        }
        var denied = Reaches(false);
        var accepted = Reaches(true);
        if (denied == null || accepted == null) return Unknown("missing edge");
        return new { status="recognised", sha256, denied, accepted, preserved,
            decisionLine=gate.GetLocation().GetLineSpan().StartLinePosition.Line+1,
            moveLine=move.GetLocation().GetLineSpan().StartLinePosition.Line+1 };
    }

    // Recognise only the closed, single-writer fixture. Any additional statement
    // between creating the file and moving it needs its own effect summary.
    static bool? StagingPath(InvocationExpressionSyntax stage, InvocationExpressionSyntax move)
    {
        if (move.Parent?.Parent is not BlockSyntax block || block.Parent is not TryStatementSyntax ||
            block.Statements.Count < 3 || !block.Statements[1].Span.Contains(stage.Span))
            return null;
        static bool Is(StatementSyntax statement, string pattern) =>
            SyntaxFactory.AreEquivalent(statement, SyntaxFactory.ParseStatement(pattern));
        if (!Is(block.Statements[0], "(bool Complete, int Bytes, string Digest) result;") ||
            !Is(block.Statements[1], """
                await using (var output = new FileStream(stage, FileMode.CreateNew, FileAccess.Write, FileShare.None, 8192, true))
                await using (var source = await response.Content.ReadAsStreamAsync(token))
                    result = await Download.StageAsync(source, output, token);
                """))
            return null;
        var preserved = true;
        foreach (var statement in block.Statements.Skip(2))
        {
            if (statement == move.Parent)
                return Is(statement, "File.Move(stage, target, overwrite: true);") ? preserved : null;
            if (Is(statement, "token.ThrowIfCancellationRequested();")) continue;
            if (Is(statement, "File.WriteAllBytes(stage, new byte[result.Bytes]);"))
            {
                preserved = false;
                continue;
            }
            const string failure = """
                return new(!result.Complete ? "oversize" : !job.Matches(result.Digest) ? "digest-mismatch" : "truncated");
                """;
            bool IsGate(string method)
            {
                var call = method + "(result.Complete, result.Bytes, length, job.Matches(result.Digest))";
                return Is(statement, call + ";") || Is(statement, $"if (!{call}) {failure}") ||
                       Is(statement, $"if ({call}) {failure}");
            }
            if (IsGate("Connection.Allow") || IsGate("Download.CanPublish")) continue;
            return null;
        }
        return null;
    }
}
