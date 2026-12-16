using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;

// One boundary only: a local MemoryStream, returned as a byte[] to a direct
// awaiting caller. Never infer anything about effects inside the next method.
static class Publication
{
    public static object Inspect(MethodDeclarationSyntax method, SemanticModel model)
    {
        static object Unknown(string reason) => new { status = "unknown", reason };
        static int Line(SyntaxNode n) => n.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
        bool RefersTo(SyntaxNode n, ISymbol s) =>
            SymbolEqualityComparer.Default.Equals(model.GetSymbolInfo(n).Symbol, s);
        IdentifierNameSyntax[] Uses(SyntaxNode scope, ISymbol s) =>
            scope.DescendantNodes().OfType<IdentifierNameSyntax>().Where(n => RefersTo(n,s)).ToArray();

        if (method.Body is not { } body || method.ContainsDiagnostics ||
            model.GetDeclaredSymbol(method) is not IMethodSymbol reader ||
            body.Statements.OfType<WhileStatementSyntax>().ToArray() is not [var loop] ||
            loop.Statement is not BlockSyntax block ||
            block.Statements.LastOrDefault() is not ExpressionStatementSyntax
                { Expression: AwaitExpressionSyntax { Expression: InvocationExpressionSyntax write } } ||
            write.Expression is not MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax receiver } ||
            model.GetSymbolInfo(write).Symbol is not IMethodSymbol { Name: "WriteAsync" } ||
            model.GetSymbolInfo(receiver).Symbol is not ILocalSymbol sink ||
            sink.Type.ToString() != "System.IO.MemoryStream")
            return Unknown("no bound local memory stream write");

        if (sink.DeclaringSyntaxReferences.SingleOrDefault()?.GetSyntax() is not VariableDeclaratorSyntax
            { Initializer.Value: BaseObjectCreationExpressionSyntax allocation } decl ||
            allocation.ArgumentList?.Arguments.Count != 0 || allocation.Initializer!=null ||
            decl.Parent?.Parent?.Parent != body || decl.SpanStart >= loop.SpanStart ||
            model.GetTypeInfo(allocation).Type?.ToString() != "System.IO.MemoryStream")
            return Unknown("sink ownership uncertain");

        if (body.Statements.Last() is not ReturnStatementSyntax { Expression: InvocationExpressionSyntax copy } ||
            copy.Expression is not MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax returned } ||
            !RefersTo(returned,sink) || model.GetSymbolInfo(copy).Symbol is not IMethodSymbol { Name:"ToArray" } ||
            body.DescendantNodes().OfType<ReturnStatementSyntax>().Count()!=1 ||
            Uses(body,sink).Length!=2)
            return Unknown("sink has another use or return path");

        var calls = method.SyntaxTree.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>()
            .Where(n => RefersTo(n,reader)).ToArray();
        if (calls is not [var call] || call.Parent is not AwaitExpressionSyntax awaited ||
            awaited.Parent is not EqualsValueClauseSyntax { Parent: VariableDeclaratorSyntax result } ||
            model.GetDeclaredSymbol(result) is not ILocalSymbol bytes ||
            result.Parent?.Parent is not LocalDeclarationStatementSyntax assignment ||
            assignment.Parent is not BlockSyntax scope ||
            call.FirstAncestorOrSelf<MethodDeclarationSyntax>() is not { } caller)
            return Unknown("expected a single bound awaited result");
        if (Uses(scope,bytes) is not [var use] ||
            use.Parent is not ArgumentSyntax { Parent.Parent: InvocationExpressionSyntax consumer } ||
            consumer.Parent is not AwaitExpressionSyntax { Parent: ReturnStatementSyntax exit } ||
            exit.Parent!=scope || scope.Statements.IndexOf(exit)!=scope.Statements.IndexOf(assignment)+1 ||
            model.GetSymbolInfo(consumer).Symbol is not IMethodSymbol next)
            return Unknown("cannot establish result handoff");

        return new {
            status="recognised", boundary="local stream to awaited result argument",
            handoff="after successful read", reader=reader.Name, caller=caller.Identifier.ValueText,
            consumer=next.Name, evidence=new { allocation=Line(decl), write=Line(write),
                copy=Line(copy), awaitResult=Line(call), consume=Line(use) }
        };
    }
}
