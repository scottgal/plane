using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

static class Normalise
{
    // Retrieval view only. Keep comments, constants, API names and test titles in their own channels.
    public static Views Body(BaseMethodDeclarationSyntax method, SemanticModel model)
    {
        SyntaxNode? body = (SyntaxNode?)method.Body ?? method.ExpressionBody;
        if (body == null) return new("", "");
        var slots = new Dictionary<ISymbol,string>(SymbolEqualityComparer.Default);
        foreach (var node in method.DescendantNodes())
        {
            if (node is not (VariableDeclaratorSyntax or ParameterSyntax or SingleVariableDesignationSyntax
                or ForEachStatementSyntax or CatchDeclarationSyntax)) continue;
            if (model.GetDeclaredSymbol(node) is ILocalSymbol or IParameterSymbol)
                slots.TryAdd(model.GetDeclaredSymbol(node)!, "v"+slots.Count);
        }
        string Render(SyntaxToken token)
        {
            if (token.Parent is not SyntaxNode n) return token.Text;
            ISymbol? symbol = n switch
            {
                IdentifierNameSyntax id => model.GetSymbolInfo(id).Symbol,
                VariableDeclaratorSyntax v when token==v.Identifier => model.GetDeclaredSymbol(v),
                SingleVariableDesignationSyntax s when token==s.Identifier => model.GetDeclaredSymbol(s),
                ParameterSyntax p when token==p.Identifier => model.GetDeclaredSymbol(p),
                ForEachStatementSyntax f when token==f.Identifier => model.GetDeclaredSymbol(f),
                CatchDeclarationSyntax c when token==c.Identifier => model.GetDeclaredSymbol(c),
                _ => null
            };
            return symbol!=null && slots.TryGetValue(symbol,out var slot) ? slot : token.Text;
        }
        var tokens=body.DescendantTokens().ToArray();
        return new(string.Join(" ",tokens.Select(t=>t.Text)),string.Join(" ",tokens.Select(Render)));
    }
}

record Views(string Original,string Slots);
