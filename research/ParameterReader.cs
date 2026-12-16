using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Operations;

// Match the explicit EOF loop. Only the argument at a particular call can close the bound.
static class ParameterReader
{
    public static object Inspect(MethodDeclarationSyntax method, SemanticModel model)
    {
        static int Line(SyntaxNode node) => node.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
        static NotSupportedException Unknown(string reason) => new(reason);
        if (model.GetDeclaredSymbol(method) is not { IsStatic: true, IsAsync: true,
                Parameters: [{ Type: var input }, { Type.SpecialType: SpecialType.System_Int64 } bound] } symbol ||
            input.ToString() != "System.Net.Http.HttpContent" ||
            model.GetDiagnostics(method.Span).Any(d => d.Severity == DiagnosticSeverity.Error))
            throw Unknown("unresolved reader signature or body");
        var body = method.Body!;
        if (body.Statements is not [_, _, LocalDeclarationStatementSyntax {
                Declaration.Variables: [{ Initializer.Value: ArrayCreationExpressionSyntax allocation }]
            }, _, WhileStatementSyntax loop, _] ||
            allocation.Type.RankSpecifiers is not [{ Sizes: [var size] }] ||
            model.GetConstantValue(size).Value is not int capacity || capacity <= 0)
            throw Unknown("expected fixed byte buffer");
        var calls = body.DescendantNodes().OfType<InvocationExpressionSyntax>().ToArray();
        if (calls is not [var open, var read, var write, var finish] ||
            !IsCall(open, "System.Net.Http.HttpContent", "ReadAsStreamAsync") ||
            !IsCall(read, "System.IO.Stream", "ReadAsync") ||
            !IsCall(write, "System.IO.MemoryStream", "Write") ||
            !IsCall(finish, "System.IO.MemoryStream", "ToArray"))
            throw Unknown("unresolved stream operations");

        bool IsCall(InvocationExpressionSyntax call, string type, string name) =>
            model.GetSymbolInfo(call).Symbol is IMethodSymbol target &&
            target.Name == name && target.ContainingType.ToString() == type;

        // Normalise.Body assigns parameter slots 0/1 and then locals in declaration order.
        // Retain exact allocation tokens and message literal, whose values can vary.
        var literals = loop.DescendantNodes().OfType<LiteralExpressionSyntax>()
            .Where(n => n.IsKind(SyntaxKind.StringLiteralExpression)).ToArray();
        if (literals is not [var message]) throw Unknown("expected one literal rejection message");
        var width = string.Join(" ", size.DescendantTokens().Select(t => t.Text));
        var args = read.ArgumentList.Arguments.Count == 1 ? "v4" : "v4 , 0 , v4 . Length";
        var expected = "{ await using var v2 = await v0 . ReadAsStreamAsync ( ) ; " +
            "using var v3 = new MemoryStream ( ) ; var v4 = new byte [ " + width + " ] ; " +
            "long v5 = 0 ; while ( true ) { var v6 = await v2 . ReadAsync ( " + args + " ) ; " +
            "if ( v6 == 0 ) break ; v5 += v6 ; if ( v5 > v1 ) throw new InvalidOperationException ( " +
            message.Token.Text + " ) ; v3 . Write ( v4 , 0 , v6 ) ; } return v3 . ToArray ( ) ; }";
        if (Normalise.Body(method, model).Slots != expected ||
            message.FirstAncestorOrSelf<ObjectCreationExpressionSyntax>() is not { } error ||
            model.GetTypeInfo(error).Type?.ToString() != "System.InvalidOperationException")
            throw Unknown("unsupported explicit EOF transfer");

        var sites = new List<object>();
        foreach (var call in method.SyntaxTree.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>())
        {
            if (call.Expression is not IdentifierNameSyntax id || id.Identifier.ValueText != symbol.Name)
                continue;
            var argument = (model.GetOperation(call) as IInvocationOperation)?.Arguments
                .SingleOrDefault(a => SymbolEqualityComparer.Default.Equals(a.Parameter, bound));
            long? value = argument?.Value.ConstantValue.Value switch {
                long n => n, int n => n, _ => null
            };
            var status = argument == null ? "unresolved" : value == null ? "dynamic" :
                value < 0 || value > long.MaxValue - capacity ? "outside-domain" : "constant";
            sites.Add(new { line = Line(call), status, rejectAbove = status == "constant" ? value : null });
        }
        return new {
            status = "symbolic",
            contract = new { version = 2, input = "bytes-read", maxChunk = capacity, initial = 0,
                update = "accumulate", rejectAbove = new { parameter = bound.Ordinal },
                order = new[] { "update", "check", "write" } },
            evidence = new { read = Line(read), write = Line(write), sites }
        };
    }
}
