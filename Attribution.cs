using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

record Lead(string Assertion, int Line, string[] Steps, string? Target);

// Follow returned values only. Reordering is restricted to edges the old index already has.
static class Attribution
{
    public static Lead[] Trace(BaseMethodDeclarationSyntax method, SemanticModel model)
    {
        var leads = new List<Lead>();
        foreach (var call in method.DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (model.GetSymbolInfo(call).Symbol is not IMethodSymbol assertion ||
                assertion.ContainingType.ToString() != "Xunit.Assert") continue;
            var args = call.ArgumentList.Arguments;
            var steps = new List<string>();
            var line = call.GetLocation().GetLineSpan().StartLinePosition.Line+1;
            Lead End(string why, string? target = null) => new(assertion.Name,line,[..steps,why],target);
            var arg = assertion.Name switch
            {
                "Equal" or "NotEqual" or "Same" or "NotSame" when args.Count==2 => 1,
                "True" or "False" or "Null" or "NotNull" or "Single" or "Empty" or "NotEmpty"
                    or "Throws" or "ThrowsAsync" or "IsType" when args.Count==1 => 0,
                _ => -1
            };
            if (arg<0 || args.Any(a=>a.NameColon!=null))
            {
                leads.Add(End("unsupported assertion"));
                continue;
            }
            Lead Follow(ExpressionSyntax value)
            {
                switch (value)
                {
                    case AwaitExpressionSyntax a: return Follow(a.Expression);
                    case ParenthesizedExpressionSyntax p: return Follow(p.Expression);
                    case PostfixUnaryExpressionSyntax p when p.OperatorToken.Text=="!": return Follow(p.Operand);
                    case LambdaExpressionSyntax { Body: ExpressionSyntax e } when assertion.Name.StartsWith("Throws"):
                        return Follow(e);
                    case MemberAccessExpressionSyntax m:
                        steps.Add(m.Name.ToString());
                        return Follow(m.Expression);
                    case ElementAccessExpressionSyntax e:
                        steps.Add("index");
                        return Follow(e.Expression);
                    case IdentifierNameSyntax id when model.GetSymbolInfo(id).Symbol is ILocalSymbol local:
                        if (local.DeclaringSyntaxReferences.SingleOrDefault()?.GetSyntax() is not VariableDeclaratorSyntax
                            { Initializer.Value: ExpressionSyntax init } || init.Span.End >= id.SpanStart)
                            return End("no unique earlier initializer");
                        if (method.DescendantNodes().OfType<IdentifierNameSyntax>().Any(n =>
                            n.SpanStart>init.Span.End && n.SpanStart<id.SpanStart &&
                            SymbolEqualityComparer.Default.Equals(model.GetSymbolInfo(n).Symbol,local) &&
                            (n.Parent is AssignmentExpressionSyntax assignment && assignment.Left==n ||
                             n.Parent is ArgumentSyntax argument && argument.RefKindKeyword.Text!="" ||
                             n.Parent is PostfixUnaryExpressionSyntax or PrefixUnaryExpressionSyntax)))
                            return End("possible reassignment");
                        steps.Add(local.Name+"@"+(init.GetLocation().GetLineSpan().StartLinePosition.Line+1));
                        return Follow(init);
                    case InvocationExpressionSyntax or BaseObjectCreationExpressionSyntax:
                        if (model.GetSymbolInfo(value).Symbol is not IMethodSymbol producer) return End("unbound");
                        if (producer.ContainingType.ToString()=="Xunit.Assert" && producer.Name=="Single" &&
                            value is InvocationExpressionSyntax single && single.ArgumentList.Arguments.Count==1)
                        {
                            steps.Add("Assert.Single");
                            return Follow(single.ArgumentList.Arguments[0].Expression);
                        }
                        if (producer.ContainingAssembly.Equals(model.Compilation.Assembly,SymbolEqualityComparer.Default))
                            return End("test helper "+producer.Name);
                        return End(producer.Name,(producer.ReducedFrom??producer).OriginalDefinition.ToString());
                    default: return End("unsupported expression");
                }
            }
            leads.Add(Follow(args[arg].Expression));
        }
        return [..leads];
    }
}
