using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

// Recognises one deliberately small read/update/check/write grammar.
// We project the byte limit only. Other checks can independently reject a read.
static class StreamRule
{
    public static object Inspect(MethodDeclarationSyntax method, SemanticModel model)
    {
        try { return Match(method, model); }
        catch (NotSupportedException e) { return new { status="unknown", reason=e.Message }; }
    }

    static object Match(MethodDeclarationSyntax method, SemanticModel model)
    {
        static NotSupportedException Unknown(string reason) => new(reason);
        static ExpressionSyntax Strip(ExpressionSyntax expr) =>
            expr is ParenthesizedExpressionSyntax p ? Strip(p.Expression) : expr;
        static int Line(SyntaxNode n) => n.GetLocation().GetLineSpan().StartLinePosition.Line+1;
        bool Same(ExpressionSyntax expr, ISymbol symbol) =>
            SymbolEqualityComparer.Default.Equals(model.GetSymbolInfo(expr).Symbol,symbol);
        bool Zero(ExpressionSyntax expr) => model.GetConstantValue(expr).Value is 0 or 0L;
        ILocalSymbol Local(ExpressionSyntax expr, SpecialType type) =>
            model.GetSymbolInfo(expr).Symbol is ILocalSymbol local && local.Type.SpecialType==type
                ? local : throw Unknown("unresolved or unsupported local type");
        if (method.ContainsDiagnostics || method.Body is not { } body ||
            body.Statements.OfType<WhileStatementSyntax>().ToArray() is not [var loop] ||
            loop.Statement is not BlockSyntax block)
            throw Unknown("expected one top-level while loop");
        if (loop.Condition.IsKind(SyntaxKind.TrueLiteralExpression))
            return ParameterReader.Inspect(method, model);
        if (loop.Condition is not BinaryExpressionSyntax cmp || !cmp.IsKind(SyntaxKind.GreaterThanExpression) ||
            !Zero(cmp.Right) || Strip(cmp.Left) is not AssignmentExpressionSyntax read ||
            !read.IsKind(SyntaxKind.SimpleAssignmentExpression) ||
            read.Right is not AwaitExpressionSyntax { Expression: InvocationExpressionSyntax input } ||
            input.Expression is not MemberAccessExpressionSyntax {Name.Identifier.ValueText:"ReadAsync"} ||
            input.ArgumentList.Arguments.Count!=1)
            throw Unknown("expected positive awaited stream reads");
        if (model.GetSymbolInfo(input).Symbol is not IMethodSymbol readMethod ||
            readMethod.ContainingType.ToString()!="System.IO.Stream")
            throw Unknown("read is not a bound Stream.ReadAsync");
        var chunk=Local(read.Left,SpecialType.System_Int32);
        var buffer=Local(input.ArgumentList.Arguments[0].Expression,SpecialType.None);
        if (buffer.Type is not IArrayTypeSymbol {ElementType.SpecialType:SpecialType.System_Byte} ||
            buffer.DeclaringSyntaxReferences[0].GetSyntax() is not VariableDeclaratorSyntax
            { Initializer.Value: ArrayCreationExpressionSyntax allocation } ||
            allocation.Type.RankSpecifiers[0].Sizes.Count!=1 ||
            model.GetConstantValue(allocation.Type.RankSpecifiers[0].Sizes[0]).Value is not int capacity ||
            capacity<=0)
            throw Unknown("expected fixed byte buffer");
        var statements=block.Statements;
        if (statements.Count<3 || statements[0] is not ExpressionStatementSyntax
            {Expression:AssignmentExpressionSyntax update} ||
            statements[1] is not IfStatementSyntax {Condition:BinaryExpressionSyntax check,
                Statement:ThrowStatementSyntax, Else:null} guard)
            throw Unknown("expected update then throwing guard");
        var counter=Local(update.Left,SpecialType.System_Int64);
        if (!Same(check.Left,counter) || model.GetConstantValue(check.Right).Value is not int limit || limit<=0 ||
            check.Kind() is not (SyntaxKind.GreaterThanExpression or SyntaxKind.GreaterThanOrEqualExpression))
            throw Unknown("expected guard on updated counter");
        if (counter.DeclaringSyntaxReferences[0].GetSyntax() is not VariableDeclaratorSyntax
            {Initializer.Value:ExpressionSyntax initial} decl || !Zero(initial) ||
            decl.Parent?.Parent?.Parent!=body || decl.SpanStart>=loop.SpanStart)
            throw Unknown("expected zero initialisation before loop");
        // Reject aliases, captured counters and intervening assignments.
        if (body.DescendantNodes().OfType<IdentifierNameSyntax>().Any(n =>
            (Same(n,counter)||Same(n,buffer)) && !loop.Span.Contains(n.Span)))
            throw Unknown("counter or buffer used outside loop");
        var mode=update.Kind() switch
        {
            SyntaxKind.AddAssignmentExpression when Same(update.Right,chunk) => "accumulate",
            SyntaxKind.SimpleAssignmentExpression when Same(update.Right,chunk) => "replace",
            SyntaxKind.SimpleAssignmentExpression when update.Right is BinaryExpressionSyntax add &&
                add.IsKind(SyntaxKind.AddExpression) && Same(add.Left,counter) && Same(add.Right,chunk) => "accumulate",
            _ => throw Unknown("unsupported counter update")
        };
        // An additional pure guard may also throw, but must not change the state.
        foreach (var other in statements.Skip(2).SkipLast(1))
            if (other is not IfStatementSyntax { Statement:ThrowStatementSyntax,Else:null } extra ||
                extra.Condition.DescendantNodesAndSelf().Any(n => n is not
                    (BinaryExpressionSyntax or IdentifierNameSyntax or LiteralExpressionSyntax or ParenthesizedExpressionSyntax)))
                throw Unknown("unmodelled effect before write");
        if (statements[^1] is not ExpressionStatementSyntax
            {Expression:AwaitExpressionSyntax {Expression:InvocationExpressionSyntax write}} ||
            write.Expression is not MemberAccessExpressionSyntax { Name.Identifier.ValueText:"WriteAsync" } ||
            write.ArgumentList.Arguments.Count!=1 ||
            write.ArgumentList.Arguments[0].Expression is not InvocationExpressionSyntax slice ||
            slice.Expression is not MemberAccessExpressionSyntax {Name.Identifier.ValueText:"AsMemory"} region ||
            !Same(region.Expression,buffer) || slice.ArgumentList.Arguments.Count!=2 ||
            !Zero(slice.ArgumentList.Arguments[0].Expression) ||
            !Same(slice.ArgumentList.Arguments[1].Expression,chunk))
            throw Unknown("expected checked chunk write last");
        if (model.GetSymbolInfo(write).Symbol is not IMethodSymbol writeMethod ||
            writeMethod.ContainingType.ToString() is not ("System.IO.MemoryStream" or "System.IO.Stream") ||
            model.GetSymbolInfo(slice).Symbol is not IMethodSymbol memoryMethod ||
            memoryMethod.ContainingType.ToString()!="System.MemoryExtensions")
            throw Unknown("unsupported output operation");
        return new {
            status="recognised",
            contract=new { version=1, input="bytes-read", maxChunk=capacity, initial=0,
                update=mode, rejectAbove=check.IsKind(SyntaxKind.GreaterThanExpression)?limit:limit-1,
                order=new[]{"update","check","write"} },
            evidence=new { init=Line(decl), read=Line(read), update=Line(update), guard=Line(guard),
                write=Line(write), otherGuards=statements.Count-3 }
        };
    }
}
