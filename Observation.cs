using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using System.Text.RegularExpressions;

record Observation(string Text, string[] Spans);

static class Extract
{
    // Report what the test says in source order. Never infer a universal guarantee.
    public static Observation[] From(BaseMethodDeclarationSyntax method, SemanticModel model)
    {
        if (method.Body is null) return [];
        var result = new List<Observation>();
        var history = new List<StatementSyntax>();
        var arrays = new HashSet<ISymbol>(SymbolEqualityComparer.Default);
        foreach (var statement in method.Body.Statements)
        {
            if (statement is not (LocalDeclarationStatementSyntax or ExpressionStatementSyntax)) break;
            if (statement.DescendantNodes().Any(n => n is ConditionalExpressionSyntax or QueryExpressionSyntax)) break;
            if (statement is ExpressionStatementSyntax { Expression: InvocationExpressionSyntax call }
                && (model.GetSymbolInfo(call).Symbol as IMethodSymbol)?.ContainingType.ToString() == "Xunit.Assert")
            {
                var args = call.ArgumentList.Arguments;
                var assertion = ((IMethodSymbol)model.GetSymbolInfo(call).Symbol!).Name;
                var expected = (assertion,args.Count) switch
                {
                    ("Equal",2) => $"expected {args[1]} to equal {args[0]}",
                    ("True" or "False" or "Null" or "NotNull" or "Empty" or "Single",1) =>
                        $"expected {args[0]} to satisfy {assertion}",
                    _ => null
                };
                if (expected is null) continue;
                var used = new HashSet<ISymbol>(SymbolEqualityComparer.Default);
                void Read(SyntaxNode n)
                {
                    foreach (var id in n.DescendantNodesAndSelf().OfType<IdentifierNameSyntax>())
                        if (model.GetSymbolInfo(id).Symbol is ILocalSymbol local) used.Add(local);
                }
                Read(call);
                var relevant = new List<StatementSyntax>();
                foreach (var prior in history.AsEnumerable().Reverse())
                {
                    if (prior is LocalDeclarationStatementSyntax local &&
                        local.Declaration.Variables.Any(v => model.GetDeclaredSymbol(v) is ISymbol s && used.Contains(s)))
                    {
                        relevant.Add(prior);
                        Read(prior);
                    }
                }
                // A caller can edit an input after it passes it to a constructor.
                foreach (var prior in history)
                    if (prior is ExpressionStatementSyntax { Expression: AssignmentExpressionSyntax
                        { Left: ElementAccessExpressionSyntax index } } &&
                        model.GetSymbolInfo(index.Expression).Symbol is ISymbol s && used.Contains(s))
                        relevant.Add(prior);
                var steps = relevant.OrderBy(n => n.SpanStart).ToList();
                var text = steps.Select(s => s is LocalDeclarationStatementSyntax l
                    ? $"set {l.Declaration.Variables}" : $"wrote array element {s.ToString().TrimEnd(';')}");
                var sentence = string.Join(", then ",text.Append("the test "+expected))+".";
                var rendered = Regex.Replace(sentence, @"\s+", " ");
                result.Add(new(rendered,steps.Append(statement).Select(Span).ToArray()));
                continue;
            }
            if (statement is LocalDeclarationStatementSyntax decl)
            {
                foreach (var variable in decl.Declaration.Variables)
                {
                    if (model.GetDeclaredSymbol(variable) is not ILocalSymbol symbol) return [..result];
                    if (variable.Initializer?.Value is IdentifierNameSyntax id &&
                        model.GetSymbolInfo(id).Symbol is ISymbol alias && arrays.Contains(alias)) return [..result];
                    if (symbol.Type is IArrayTypeSymbol) arrays.Add(symbol);
                }
            }
            else if (statement is not ExpressionStatementSyntax { Expression: AssignmentExpressionSyntax a } ||
                     !a.IsKind(SyntaxKind.SimpleAssignmentExpression) ||
                     a.Left is not ElementAccessExpressionSyntax indexed ||
                     model.GetSymbolInfo(indexed.Expression).Symbol is not ISymbol target ||
                     !arrays.Contains(target)) break;
            history.Add(statement);
        }
        return [..result];
    }

    static string Span(SyntaxNode node)
    {
        var span = node.GetLocation().GetLineSpan();
        return $"{span.StartLinePosition.Line+1}-{span.EndLinePosition.Line+1}";
    }
}
