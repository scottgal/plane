using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

internal static class BoxEdits
{
    // Restricted grammar for this spike. Each proposal changes one boundary.
    public static IEnumerable<string> Propose(string source)
    {
        var expression = SyntaxFactory.ParseExpression(source);
        if (expression.ContainsDiagnostics || expression.ContainsDirectives)
            throw new InvalidDataException("Expected a single C# expression");
        foreach (var binary in expression.DescendantNodesAndSelf().OfType<BinaryExpressionSyntax>())
        {
            if (binary.Kind() is not (SyntaxKind.LessThanExpression or SyntaxKind.LessThanOrEqualExpression))
                continue;
            var token = binary.OperatorToken;
            var replacement = token.IsKind(SyntaxKind.LessThanToken) ? "<=" : "<";
            yield return source[..token.SpanStart] + replacement + source[token.Span.End..];
        }
    }
}
