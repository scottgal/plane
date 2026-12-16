using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.Json;

static class Corpus
{
    // A syntax pass over Git blobs. Never load project files, generators or assemblies.
    public static void Scan()
    {
        while (Console.ReadLine() is { } data)
        {
            using var stream = new MemoryStream(Convert.FromBase64String(data));
            using var reader = new StreamReader(stream);
            var tree = CSharpSyntaxTree.ParseText(reader.ReadToEnd());
            var root = tree.GetRoot();
            var items = new List<object>();
            foreach (var method in root.DescendantNodes().OfType<MethodDeclarationSyntax>())
            {
                var owner = method.Ancestors().OfType<TypeDeclarationSyntax>().FirstOrDefault()?.Identifier.ValueText;
                var attributes = method.AttributeLists.SelectMany(a => a.Attributes)
                    .Select(a => a.Name.ToString().Split('.').Last().Replace("Attribute", "")).ToArray();
                var test = attributes.Any(a => a is "Fact" or "Theory" or "Test" or "TestCase" or
                    "TestCaseSource" or "TestMethod" or "DataTestMethod" or "InlineData");
                var calls = method.DescendantNodes().OfType<InvocationExpressionSyntax>()
                    .Select(i => i.Expression switch {
                        MemberAccessExpressionSyntax m => m.Name.Identifier.ValueText,
                        MemberBindingExpressionSyntax m => m.Name.Identifier.ValueText,
                        SimpleNameSyntax n => n.Identifier.ValueText,
                        _ => ""
                    }).Where(s => s.Length > 0).Distinct().ToArray();
                var checks = test ? method.DescendantNodes().OfType<MemberAccessExpressionSyntax>()
                    .Where(m => m.Expression.ToString() is "Assert" or "CollectionAssert" or "StringAssert"
                        || m.Expression is InvocationExpressionSyntax { Expression: MemberAccessExpressionSyntax
                            { Name.Identifier.ValueText: "Should" } })
                    .Select(m => m.Name.Identifier.ValueText).Distinct().ToArray() : [];
                items.Add(new object[] { test ? "test" : "method", owner + "." + method.Identifier.ValueText,
                    method.GetLocation().GetLineSpan().StartLinePosition.Line + 1,
                    string.Join(" ", calls), string.Join(" ", checks) });
            }
            Console.WriteLine(JsonSerializer.Serialize(new { items, partial = root.ContainsDiagnostics }));
        }
    }
}
