using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;

static class Specialise
{
    public static string Project(string source, string name, int limit, int cap)
    {
        var tree = CSharpSyntaxTree.ParseText(source);
        var imports = CSharpSyntaxTree.ParseText(
            "global using System; global using System.IO; global using System.Net.Http; global using System.Threading.Tasks;");
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator).Select(path => MetadataReference.CreateFromFile(path));
        var model = CSharpCompilation.Create("Projection", [tree, imports], references).GetSemanticModel(tree);
        var method = tree.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == name);
        var rule = JsonSerializer.SerializeToElement(ParameterReader.Inspect(method, model));
        var original = rule.GetProperty("contract").GetProperty("maxChunk").GetInt32();
        if (cap > original || method.ContainsDirectives || method.Body is not { } body)
            throw new NotSupportedException("Only narrow an already recognised reader");

        // Keep the input lifetime inside the helper. Even a failed DisposeAsync must
        // complete before we mutate the caller's destination.
        var size = body.DescendantNodes().OfType<ArrayCreationExpressionSyntax>().Single()
            .Type.RankSpecifiers.Single().Sizes.Single();
        var guard = body.DescendantNodes().OfType<ThrowStatementSyntax>().Single();
        var input = method.ParameterList.Parameters[0].Identifier.Text;
        var bound = method.ParameterList.Parameters[1].Identifier.Text;
        string Reader(string id, int width)
        {
            var rewritten = body.ReplaceNodes(new SyntaxNode[] { size, guard }, (node, _) =>
                node == size ? SyntaxFactory.ParseExpression(width.ToString()) :
                    SyntaxFactory.ParseStatement("return null;"));
            return $$"""
                private static async Task<byte[]?> {{id}}(HttpContent {{input}})
                {
                    const long {{bound}} = {{limit}}L;
                    {{string.Join("\n", rewritten.Statements.Select(s => s.WithoutTrivia().ToString()))}}
                }
                """;
        }
        var code = $$"""
            static class Projection
            {
                {{Reader("WideAsync", original)}}
                {{Reader("NarrowAsync", cap)}}
                public static async Task<bool> ReadAsync(HttpContent source, List<byte> output, bool wide = false)
                {
                    var bytes = wide ? await WideAsync(source) : await NarrowAsync(source);
                    if (bytes is null) return false;
                    output.AddRange(bytes);
                    return true;
                }
            }
            """;
        return CSharpSyntaxTree.ParseText(code).GetRoot().NormalizeWhitespace(eol: "\n").ToFullString();
    }
}
