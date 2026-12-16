using System.Security.Cryptography;
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

static class StageSummary
{
    // Slots 0..2 are the parameters. 3..6 are hash, buffer, count and read size.
    // Match the whole body, including effect order. Only expose finite alternatives.
    const string Shape = """
        { using var v3 = IncrementalHash . CreateHash ( HashAlgorithmName . SHA256 ) ;
        var v4 = new byte [ Width ] ;
        var v5 = 0 ;
        while ( true ) {
            var v6 = await v0 . ReadAsync ( v4 , v2 ) ;
            if ( v6 == 0 ) return ( EOF , v5 , Convert . ToHexStringLower ( v3 . GetHashAndReset ( ) ) ) ;
            if ( Reject ( v5 , v6 ) ) return ( REJECTED , v5 , "" ) ;
            await v1 . WriteAsync ( v4 . AsMemory ( 0 , WRITE ) , v2 ) ;
            v3 . AppendData ( v4 , 0 , HASH ) ;
            v5 UPDATE v6 ;
        } }
        """;

    public static object Read(string file)
    {
        var bytes = File.ReadAllBytes(file);
        var sha256 = Convert.ToHexStringLower(SHA256.HashData(bytes));
        object Unknown(string reason) => new { status = "unknown", reason, sha256 };
        var tree = CSharpSyntaxTree.ParseText(System.Text.Encoding.UTF8.GetString(bytes));
        var imports = CSharpSyntaxTree.ParseText("""
            global using System;
            global using System.IO;
            global using System.Threading;
            global using System.Threading.Tasks;
            """);
        var references = ((string)AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES")!)
            .Split(Path.PathSeparator).Select(path => MetadataReference.CreateFromFile(path));
        var compilation = CSharpCompilation.Create("Stage", [tree, imports], references,
            new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary));
        if (tree.GetRoot().ContainsDirectives || compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error))
            return Unknown("conditional or invalid source");
        var model = compilation.GetSemanticModel(tree);
        var methods = tree.GetRoot().DescendantNodes().OfType<MethodDeclarationSyntax>()
            .Where(m => m.Identifier.ValueText == "StageAsync").ToArray();
        if (methods.Length != 1 || model.GetDeclaredSymbol(methods[0]) is not
            { IsAsync: true, IsStatic: true, ContainingType.Name: "Download" } symbol ||
            !symbol.Parameters.Select(p => p.Type.ToDisplayString()).SequenceEqual(
                ["System.IO.Stream", "System.IO.Stream", "System.Threading.CancellationToken"]))
            return Unknown("expected one Download.StageAsync stream reader");
        var method = methods[0];
        var slots = Normalise.Body(method, model).Slots;
        var pattern = Regex.Escape(Regex.Replace(Shape, @"\s+", " "))
            .Replace("WRITE", "(?<write>v6|0)")
            .Replace("HASH", "(?<hash>v6|0)")
            .Replace("EOF", "(?<eof>true|false)")
            .Replace("REJECTED", "(?<rejected>true|false)")
            .Replace("UPDATE", @"(?<update>\+=|=)");
        var match = Regex.Match(slots, "^" + pattern + "$");
        if (!match.Success) return Unknown("unsupported staging loop or effect order");
        var calls = method.DescendantNodes().OfType<InvocationExpressionSyntax>()
            .Select(c => model.GetSymbolInfo(c).Symbol as IMethodSymbol).ToArray();
        if (calls.Any(c => c == null) || !calls.Select(c => c!.ContainingType.ToDisplayString())
            .SequenceEqual(["System.Security.Cryptography.IncrementalHash", "System.IO.Stream",
                "System.Convert", "System.Security.Cryptography.IncrementalHash", "Download",
                "System.IO.Stream", "System.MemoryExtensions", "System.Security.Cryptography.IncrementalHash"]))
            return Unknown("unexpected call binding");
        var width = symbol.ContainingType.GetMembers("Width").OfType<IFieldSymbol>().SingleOrDefault();
        if (width?.ConstantValue is not int capacity || capacity <= 0)
            return Unknown("expected positive fixed buffer width");
        return new {
            status = "recognised", sha256, capacity,
            writeLength = match.Groups["write"].Value == "v6" ? "size" : "zero",
            hashLength = match.Groups["hash"].Value == "v6" ? "size" : "zero",
            eofComplete = match.Groups["eof"].Value == "true",
            rejectedComplete = match.Groups["rejected"].Value == "true",
            update = match.Groups["update"].Value == "+=" ? "accumulate" : "replace",
            lines = method.DescendantNodes().Where(n => n is ReturnStatementSyntax or AssignmentExpressionSyntax)
                .Select(n => n.GetLocation().GetLineSpan().StartLinePosition.Line + 1)
        };
    }
}
