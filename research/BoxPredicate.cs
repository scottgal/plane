using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Security.Cryptography;

// Only the return expression may vary. The reviewed record definitions,
// validation, parameter bindings and ordinary integer operators stay fixed.
internal static class BoxPredicate
{
    private const string Digest = "E19218EBBC54F74AF6455C1DDF51440C60B3426C4DBA6074C639706EEF0D9201";

    public static object Read(string path, bool variant)
    {
        var bytes = File.ReadAllBytes(path);
        if (Convert.ToHexString(SHA256.HashData(bytes)) != Digest)
            throw new InvalidDataException("Expected the reviewed packing revision");

        var source = System.Text.Encoding.UTF8.GetString(bytes);
        var root = CSharpSyntaxTree.ParseText(source).GetRoot();
        var method = root.DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Single(m => m.Identifier.ValueText == "Overlaps");
        var original = method.Body!.Statements.OfType<ReturnStatementSyntax>().Single().Expression!;
        var node = variant ? SyntaxFactory.ParseExpression(Console.In.ReadToEnd()) : original;
        var model = node.ContainsDiagnostics || node.ContainsDirectives ? null : Translate(node);
        return new { model, original = original.ToString(), sourceHash = Digest };
    }

    private static string? Translate(ExpressionSyntax node)
    {
        if (node is ParenthesizedExpressionSyntax group)
            return Translate(group.Expression);
        if (node is PrefixUnaryExpressionSyntax unary && unary.Kind() == SyntaxKind.LogicalNotExpression)
            return Translate(unary.Operand) is { } inner ? $"(not {inner})" : null;
        if (node is not BinaryExpressionSyntax binary) return null;
        var op = binary.Kind() switch
        {
            SyntaxKind.LogicalAndExpression => "and",
            SyntaxKind.LogicalOrExpression => "or",
            SyntaxKind.LessThanExpression => "<",
            SyntaxKind.LessThanOrEqualExpression => "<=",
            _ => null
        };
        if (op is null) return null;
        var logical = op is "and" or "or";
        var left = logical ? Translate(binary.Left) : Coordinate(binary.Left);
        var right = logical ? Translate(binary.Right) : Coordinate(binary.Right);
        return left is null || right is null ? null : $"({op} {left} {right})";
    }

    private static string? Coordinate(ExpressionSyntax node)
    {
        if (node is ParenthesizedExpressionSyntax group)
            return Coordinate(group.Expression);
        if (node is MemberAccessExpressionSyntax member)
            return Field(member, "Position");
        // Widen the position before addition. Int32 addition can wrap.
        if (node is BinaryExpressionSyntax
            {
                Left: CastExpressionSyntax { Type: PredefinedTypeSyntax type, Expression: MemberAccessExpressionSyntax position },
                Right: MemberAccessExpressionSyntax size
            } sum && sum.Kind() == SyntaxKind.AddExpression && type.Keyword.IsKind(SyntaxKind.LongKeyword)
            && Field(position, "Position") is { } p && Field(size, "Size") is { } w)
            return $"(+ {p} {w})";
        return null;
    }

    private static string? Field(MemberAccessExpressionSyntax node, string property)
    {
        if (node.Expression is not MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax parameter } access
            || access.Name.Identifier.ValueText != property || parameter.Identifier.ValueText is not ("a" or "b"))
            return null;
        var suffix = (property, node.Name.Identifier.ValueText) switch
        {
            ("Position", "X") => "x", ("Position", "Y") => "y", ("Position", "Z") => "z",
            ("Size", "Width") => "w", ("Size", "Depth") => "d", ("Size", "Height") => "h",
            _ => null
        };
        return suffix is null ? null : parameter.Identifier.ValueText + suffix;
    }
}
