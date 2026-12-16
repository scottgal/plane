using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

// One recognised family. A match identifies the strategy, leaving one free parameter.
sealed record StagedReader(int Limit)
{
    // These effects are common to the two exact shapes recognised below.
    public static System.Text.Json.Nodes.JsonObject Transfers() => new()
    {
        ["chunkDestination"] = "private byte buffer",
        ["onSuccess"] = "append",
        ["onRejection"] = "discard",
        ["onInterruption"] = "discard"
    };

    public static string Snapshot(string name) => string.Join("\n",
        File.ReadLines($"khloe/{name}.txt").Where(line => !line.StartsWith("```")));

    public string Emit(bool clearOnReject = false, bool useHelper = false) => $$"""
        public static bool ReadChecked(IEnumerable<byte[]> input, List<byte> sink)
        {
            List<byte> buffer = new List<byte>();
            foreach (var part in input)
            {
                if ({{(useHelper ? "Reject(buffer.Count, part.Length)" : $"buffer.Count + part.Length > {Limit}")}}) { {{(clearOnReject ? "buffer.Clear(); " : "")}}return false; }
                buffer.AddRange(part);
            }
            sink.AddRange(buffer);
            return true;
        }
        """;

    private static readonly MetadataReference[] References =
        ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
        .Split(Path.PathSeparator).Select(path => MetadataReference.CreateFromFile(path)).ToArray();

    private static (string Slots, int Limit)? Inspect(string source)
    {
        var tree = CSharpSyntaxTree.ParseText(
            "using System.Collections.Generic; static class Candidate {\n" + source + "\n}");
        var compilation = CSharpCompilation.Create("Reader", [tree], References,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        if (compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error) ||
            tree.GetRoot().ContainsDirectives ||
            tree.GetRoot() is not CompilationUnitSyntax {
                Members: [ClassDeclarationSyntax { Members: [MethodDeclarationSyntax method] }] } ||
            method.ParameterList.Parameters.Count != 2 || method.AttributeLists.Count != 0 ||
            method.Modifiers.ToString() != "public static" || method.ReturnType.ToString() != "bool" ||
            method.Identifier.Text != "ReadChecked" || method.TypeParameterList != null ||
            method.ParameterList.Parameters[0].Type?.ToString() != "IEnumerable<byte[]>" ||
            method.ParameterList.Parameters[1].Type?.ToString() != "List<byte>" ||
            method.ParameterList.Parameters.Any(p => p.Modifiers.Count + p.AttributeLists.Count != 0 || p.Default != null))
            return null;
        var tests = method.DescendantNodes().OfType<IfStatementSyntax>().ToArray();
        if (tests is not [{ Condition: BinaryExpressionSyntax {
                Right: LiteralExpressionSyntax { Token.Value: int bound } } comparison }] ||
            bound <= 0 || comparison.OperatorToken.Text is not (">" or ">="))
            return null;
        var limit = bound - (comparison.OperatorToken.Text == ">=" ? 1 : 0);
        var tokens = Normalise.Body(method, compilation.GetSemanticModel(tree)).Slots;
        return (tokens.Replace($" {comparison.OperatorToken.Text} {comparison.Right} )", " > LIMIT )"), limit);
    }

    public static StagedReader? Read(string source)
    {
        var candidate = Inspect(source);
        if (candidate is null) return null;
        var reader = new StagedReader(candidate.Value.Limit);
        // Only the fresh, unaliased buffer may be cleared immediately before rejection.
        if (candidate.Value.Slots == Inspect(reader.Emit())?.Slots) return reader;
        return candidate.Value.Slots == Inspect(reader.Emit(clearOnReject: true))?.Slots ? reader : null;
    }
}
