using Microsoft.Build.Locator;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.MSBuild;
using Mostlylucid.DocSummarizer.Scoring;
using StyloFlow.Retrieval;
using System.Text.Json;
using System.Text.RegularExpressions;
using System.Security.Cryptography;

if (args is [("box" or "box-variant"), var boxFile])
{
    Console.WriteLine(JsonSerializer.Serialize(BoxPredicate.Read(boxFile, args[0] == "box-variant")));
}
else if (args is ["handoff", var consumerFile])
{
    Console.WriteLine(JsonSerializer.Serialize(Handoff.Read(consumerFile)));
}
else if (args is ["proof-closure", var assemblyFile])
{
    Console.WriteLine(JsonSerializer.Serialize(ProofClosure.Read(assemblyFile)));
}
else if (args is ["flow", var callerFile])
{
    Console.WriteLine(JsonSerializer.Serialize(PublicationFlow.Read(callerFile)));
}
else if (args is ["stage", var stageFile])
{
    Console.WriteLine(JsonSerializer.Serialize(StageSummary.Read(stageFile)));
}
else if (args is ["corpus"])
{
    Corpus.Scan();
}
else if (args is [("stream" or "publication"), var inputFile, var reader])
{
    Console.WriteLine(JsonSerializer.Serialize(Guard.Read(inputFile,reader,null,publication: args[0]=="publication")));
}
else if (args is ["guard", var sourceFile, var methodName, var operand])
{
    Console.WriteLine(JsonSerializer.Serialize(Guard.Read(sourceFile,methodName,operand)));
}
else if (args is ["index", var project, var output])
{
    MSBuildLocator.RegisterDefaults();
    await Index(Path.GetFullPath(project), output);
}
else if (args is [("find" or "rank"), var file, var query])
{
    var cards = JsonSerializer.Deserialize<Card[]>(File.ReadAllText(file))!;
    var names = Rank(cards, c => c.Test.Split('.').Last(), query);
    var symbols = Rank(cards, c => string.Join(" ", c.Paths.Select(p => p.Target)), query);
    var checks = Rank(cards, c => string.Join(" ", c.Assertions), query);
    var fused = RrfFusion.Fuse<Card>([new(names), new(symbols), new(checks)], c => c.Test);
    if (args[0] == "rank")
    {
        Console.WriteLine(JsonSerializer.Serialize(fused.OrderByDescending(x=>x.Score)
            .ThenBy(x=>x.Item.Test,StringComparer.Ordinal).Select(x=>x.Item.Test)));
        return;
    }
    foreach (var hit in fused.Take(3))
    {
        var card = hit.Item;
        Console.WriteLine($"{card.Test}  {card.Location}");
        foreach (var check in card.Assertions) Console.WriteLine($"  {check}");
        foreach (var path in card.Paths) Console.WriteLine($"  {path.Via} -> {path.Target}  {path.Location}");
    }
    if (fused.Count == 0) Console.WriteLine("No lexical match.");
}
else
{
    Console.Error.WriteLine("index TEST.csproj INDEX.json | find INDEX.json 'query' | guard FILE METHOD LOCAL | stream FILE METHOD | publication FILE METHOD | stage FILE | flow FILE | proof-closure DLL | handoff FILE | box FILE");
    Environment.ExitCode = 2;
}

static Card[] Rank(Card[] cards, Func<Card,string> field, string query)
{
    static string Split(string s) => Regex.Replace(s, @"(?<=[a-z0-9])(?=[A-Z])|_|[^a-zA-Z0-9]+", " ").ToLowerInvariant();
    var scorer = new Bm25Scorer();
    scorer.Initialize(cards.Select(c => Split(field(c))));
    return cards.Select(c => (c, score: scorer.Score(Split(query), Split(field(c)))))
        .Where(x => x.score > 0).OrderByDescending(x => x.score).ThenBy(x=>x.c.Test,StringComparer.Ordinal).Select(x => x.c).ToArray();
}

static async Task Index(string project, string output)
{
    using var workspace = MSBuildWorkspace.Create(new Dictionary<string,string> { ["Configuration"] = "Release" });
    var tests = await workspace.OpenProjectAsync(project);
    var root = Path.GetDirectoryName(project)!;
    var methods = new Dictionary<string,Method>();
    var cards = new List<Card>();
    static string Key(IMethodSymbol m) => m.ContainingAssembly.Name + ":" + (m.ReducedFrom ?? m).OriginalDefinition.GetDocumentationCommentId();
    foreach (var p in tests.Solution.Projects)
    {
        var compilation = (await p.GetCompilationAsync())!;
        var errors = compilation.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error).Take(3).ToList();
        if (errors.Count > 0) throw new Exception(string.Join("\n", errors));
        foreach (var tree in compilation.SyntaxTrees)
        {
            var model = compilation.GetSemanticModel(tree);
            foreach (var method in tree.GetRoot().DescendantNodes().OfType<BaseMethodDeclarationSyntax>().Where(m => m is MethodDeclarationSyntax or ConstructorDeclarationSyntax))
            {
                if (model.GetDeclaredSymbol(method) is not IMethodSymbol symbol) continue;
                var calls = method.DescendantNodes().OfType<InvocationExpressionSyntax>().ToArray();
                var edges = method.DescendantNodes().Where(n => n is InvocationExpressionSyntax or BaseObjectCreationExpressionSyntax)
                    .Select(c => model.GetSymbolInfo(c).Symbol).OfType<IMethodSymbol>()
                    .Where(m => m.GetDocumentationCommentId() != null).Select(Key).Distinct().ToArray();
                var isTest = p.Id == tests.Id && symbol.GetAttributes().Any(a =>
                    a.AttributeClass?.ToString() is "Xunit.FactAttribute" or "Xunit.TheoryAttribute");
                var checks = calls.Where(c => (model.GetSymbolInfo(c).Symbol as IMethodSymbol)?.ContainingType.ToString() == "Xunit.Assert")
                    .Select(c => c.ToString()).ToArray();
                var loc = Path.GetRelativePath(root,tree.FilePath) + ":" + (symbol.Locations[0].GetLineSpan().StartLinePosition.Line+1);
                var digest = Convert.ToHexString(SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(method.ToString())));
                methods[Key(symbol)] = new(symbol.ToString()!,loc,digest,edges,checks,isTest,p.Id == tests.Id, isTest ? method.ToString() : "", isTest ? Extract.From(method,model) : [], isTest ? Attribution.Trace(method,model) : [], isTest ? Normalise.Body(method,model) : new("", ""));
            }
        }
    }
    foreach (var test in methods.Values.Where(m => m.IsTest).OrderBy(m => m.Name))
    {
        var paths = new List<Edge>();
        foreach (var target in test.Calls.Where(methods.ContainsKey).Select(k => methods[k]).Where(m => !m.InTests))
        {
            paths.Add(new("test",target.Name,target.Location,target.Hash));
            foreach (var next in target.Calls.Where(methods.ContainsKey).Select(k => methods[k]).Where(m => !m.InTests))
                paths.Add(new(target.Name,next.Name,next.Location,next.Hash));
        }
        cards.Add(new(test.Name,test.Location,test.Hash,test.Checks,paths.ToArray(),test.Source,test.Observations,
            test.Leads.Select(l => l.Target!=null && !paths.Any(p => p.Via=="test" && p.Target==l.Target)
                ? l with { Target=null, Steps=[..l.Steps,"outside indexed direct calls"] } : l).ToArray(),test.Normalised));
    }
    if (cards.Count == 0) throw new Exception("No xUnit methods found.");
    File.WriteAllText(output,JsonSerializer.Serialize(cards,new JsonSerializerOptions { WriteIndented = true }));
    Console.WriteLine($"{cards.Count} test methods, {cards.Count(c=>c.Paths.Length>0)} with production calls");
}

record Method(string Name,string Location,string Hash,string[] Calls,string[] Checks,bool IsTest,bool InTests,string Source,Observation[] Observations,Lead[] Leads,Views Normalised);
record Card(string Test,string Location,string Hash,string[] Assertions,Edge[] Paths,string Source,Observation[] Observations,Lead[] Leads,Views Normalised);
record Edge(string Via,string Target,string Location,string Hash);
