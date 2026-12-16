using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Security.Cryptography;

static class Guard
{
    // Restricted to one C# source shape: if (longLocal > constant) throw ...
    public static object Read(string file, string methodName, string? operand, bool publication = false)
    {
        var data = File.ReadAllBytes(file);
        var tree = CSharpSyntaxTree.ParseText(System.Text.Encoding.UTF8.GetString(data));
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator).Select(path => MetadataReference.CreateFromFile(path));
        var imports = CSharpSyntaxTree.ParseText("global using System; global using System.IO; global using System.Net.Http; global using System.Threading.Tasks;");
        var model = CSharpCompilation.Create("Guard", [tree,imports], references).GetSemanticModel(tree);
        var method = tree.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText==methodName);
        if (publication) return Publication.Inspect(method,model);
        if (operand is null) return StreamRule.Inspect(method,model);
        var guard = method.DescendantNodes().OfType<IfStatementSyntax>()
            .Single(s => s.Condition is BinaryExpressionSyntax { Left: IdentifierNameSyntax n }
                && n.Identifier.ValueText==operand && s.Statement is ThrowStatementSyntax);
        var test = (BinaryExpressionSyntax)guard.Condition;
        var op = test.Kind() switch
        {
            SyntaxKind.GreaterThanExpression => ">",
            SyntaxKind.GreaterThanOrEqualExpression => ">=",
            _ => throw new NotSupportedException("unsupported guard")
        };
        if (model.GetSymbolInfo(test.Left).Symbol is not ILocalSymbol local ||
            local.Type.SpecialType!=SpecialType.System_Int64 ||
            model.GetConstantValue(test.Right).Value is not int limit || limit<0)
            throw new NotSupportedException("only Int64 local vs nonnegative Int32 constant");
        return new { methodName, operand, op, limit, effect="throw",
            file=Path.GetFileName(file), line=guard.GetLocation().GetLineSpan().StartLinePosition.Line+1,
            sha256=Convert.ToHexString(SHA256.HashData(data)) };
    }
}
