using System.Diagnostics;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;

if (args is not ["specialise", _, _] && (args.Length != 1 || args[0] is not ("contract" or "generate" or "repair" or "guided" or "transfer" or "steps" or "render" or "roundtrip" or "emit" or "emit-il" or "test")))
    throw new ArgumentException("Run from Plane root with contract, generate, repair, guided, transfer, steps, render, roundtrip, emit, emit-il, test or specialise FILE METHOD");

var recipe = JsonNode.Parse(File.ReadAllText("web/publication.recipe.json"))!;
var expected = JsonNode.Parse("""
{"reader":"original.py","publicBytes":{"success":"visible","rejected":"withheld","interrupted":"withheld"},
 "signals":{"success":"return True","rejected":"return False","interrupted":"raise OSError"},
 "domain":{"limit":10485760,"maxChunk":8192,"iteratorErrors":["OSError"],"sink":"infallible-bytearray"}}
""")!;
var domain = recipe["domain"]!;
var limit = domain["limit"]!.GetValue<int>();
var cap = domain["maxChunk"]!.GetValue<int>();
expected["domain"]!["limit"] = limit;
expected["domain"]!["maxChunk"] = cap;
if (!JsonNode.DeepEquals(recipe, expected) || cap <= 0 || limit < cap || limit > int.MaxValue - cap)
    throw new InvalidDataException("Unsupported reader policy");

Rule[] Decisions(int limit) => [
    new(0, 0, limit, "retain the bytes privately in order and continue"),
    new(0, limit + 1, limit + cap, Exit("rejected") + " immediately without another read"),
    new(1, 0, limit, Exit("success")),
    new(2, 0, limit, Exit("interrupted"))
];
var rows = Decisions(limit);
string Exit(string outcome)
{
    var publication = recipe["publicBytes"]![outcome]!.GetValue<string>() == "visible"
        ? "append every input byte to output" : "leave output unchanged";
    var signal = recipe["signals"]![outcome]!.GetValue<string>() switch {
        "return True" => "return true",
        "return False" => "return false",
        "raise OSError" => "propagate the original IOException instance",
        _ => throw new InvalidDataException()
    };
    return publication + " and " + signal;
}

if (!Partition(rows)) throw new InvalidDataException("Missing or overlapping decision");
if (args is ["specialise", var file, var method])
{
    Console.WriteLine(Specialise.Project(File.ReadAllText(file), method, limit, cap));
    return;
}
if (args[0] == "emit-il")
{
    var reader = StagedReader.Read(StagedReader.Snapshot("guided"));
    if (reader is null || reader.Limit != limit) throw new InvalidDataException("Reader drift");
    Console.WriteLine($$"""
        static class Candidate
        {
            [NoAlloc]
            public static bool Reject(int count, int length) => count + length > {{reader.Limit}};
            {{reader.Emit(useHelper: true).Replace("\n", "\n    ")}}
        }
        """);
    return;
}
if (args[0] == "emit")
{
    Console.WriteLine(new StagedReader(rows[0].Max).Emit());
    return;
}
if (args[0] == "roundtrip")
{
    var requested = new StagedReader(limit);
    var generated = StagedReader.Snapshot("guided");
    var recovered = StagedReader.Read(generated);
    var transferred = StagedReader.Snapshot("steps-response");
    var actual = StagedReader.Read(transferred);
    if (actual != requested || !JsonNode.DeepEquals(StagedReader.Transfers(), ExtractStrategy()) ||
        StagedReader.Read(transferred.Replace("pending.Clear()", "output.Clear()")) != null ||
        StagedReader.Read(transferred.Replace("pending.Clear()", "output.AddRange(pending)")) != null ||
        StagedReader.Read(StagedReader.Snapshot("transferred")) != null)
        throw new InvalidDataException("Unexpected transfer recognition");
    if (recovered != requested || !Decisions(recovered.Limit).SequenceEqual(rows) ||
        StagedReader.Read(recovered.Emit()) != recovered ||
        StagedReader.Read(generated.Replace("privateList", "temp").Replace("chunk", "segment")) != recovered ||
        StagedReader.Read(generated.Replace("10485760", "10485759")) != new StagedReader(limit - 1) ||
        StagedReader.Read(generated.Replace("> 10485760", ">= 10485761")) != recovered ||
        StagedReader.Read(generated.Replace("return false", "return true")) != null ||
        StagedReader.Read(StagedReader.Snapshot("first")) != null ||
        StagedReader.Read(StagedReader.Snapshot("second")) != null)
        throw new InvalidDataException("Unexpected normalisation");
    Console.WriteLine(JsonSerializer.Serialize(new {
        recovered, transfers = StagedReader.Transfers(), assumedMaxChunk = cap, decisions = Decisions(recovered.Limit)
    }, new JsonSerializerOptions { WriteIndented = true }));
    return;
}
if (args[0] == "test")
{
    if (Partition(rows[..3]) || Partition([.. rows, rows[0]]) ||
        Partition([rows[0] with { Max = limit - 1 }, .. rows[1..]]))
        throw new InvalidDataException("Bad partition accepted");
    Console.WriteLine("Unique coverage confirmed. Missing fault, duplicate rule and boundary gap rejected.");
    return;
}
var prompt = $"""
Write only a C# method inside a static class, without fences, class wrapper, usings or commentary.
Signature: public static bool ReadChecked(IEnumerable<byte[]> chunks, List<byte> output)
Available namespaces: System, System.Collections.Generic, System.IO. No LINQ.
Input is a single-pass sequence of stable byte arrays of length 1 through {cap}.
Output may contain prior bytes. Writes succeed. No external effects.
Start at zero. Total counts input bytes only, including the current chunk.
For each event apply the matching rule. End means normal completion including empty input.
{string.Join("\n", rows.Select(r => r.ToString()))}
""";
if (args[0] == "contract")
{
    Console.WriteLine(prompt);
    return;
}
if (args[0] == "repair")
{
    prompt += "\nPrevious rejected answer:\n" + File.ReadAllText("khloe/first.txt") +
        "\nObservations from independent execution:\n" + File.ReadAllText("khloe/feedback.txt") +
        "\nCorrect the method. Return only the method.";
}
if (args[0] == "guided") prompt += "\n" + File.ReadAllText("khloe/state.txt");
if (args[0] is "transfer" or "steps" or "render")
{
    var strategy = ExtractStrategy();
    if (args[0] == "transfer")
        prompt += "\nRecovered state transitions:\n" + strategy.ToJsonString();
    else
    {
        var steps = Render(strategy, limit);
        if (args[0] == "render")
        {
            Console.WriteLine(steps);
            return;
        }
        prompt += "\nTranslate these steps into the method:\n" + steps;
    }
}
using var client = new HttpClient { Timeout = TimeSpan.FromMinutes(3) };
using var response = await client.PostAsJsonAsync("http://127.0.0.1:11434/api/generate",
    new { model = "qwen2.5-coder:3b", prompt, stream = false, options = new { temperature = 0, seed = 42, num_predict = 600 } });
response.EnsureSuccessStatusCode();
var result = await response.Content.ReadFromJsonAsync<JsonElement>();
Console.WriteLine(result.GetProperty("response").GetString());

bool Partition(Rule[] rules)
{
    // The only possible next events are a valid chunk, EOF or a read fault.
    var terms = rules.Select(r => $"(ite (and (= event {r.Event}) (<= {r.Min} total {r.Max})) 1 0)");
    var query = $"""
    (set-logic QF_LIA)
    (declare-const event Int)
    (declare-const total Int)
    (assert (or (and (= event 0) (<= 1 total {limit + cap}))
                (and (<= 1 event 2) (<= 0 total {limit}))))
    (assert (distinct 1 (+ {string.Join(" ", terms)})))
    (check-sat)
    """;
    using var solver = Process.Start(new ProcessStartInfo("z3", "-in") {
        RedirectStandardInput = true, RedirectStandardOutput = true, UseShellExecute = false
    })!;
    solver.StandardInput.WriteLine(query);
    solver.StandardInput.Close();
    var answer = solver.StandardOutput.ReadToEnd().Trim();
    solver.WaitForExit();
    if (solver.ExitCode != 0 || answer is not ("sat" or "unsat"))
        throw new InvalidOperationException(answer);
    return answer == "unsat";
}

static JsonObject ExtractStrategy()
{
    using var extraction = Process.Start(new ProcessStartInfo("python3", "web/strategy.py") {
        RedirectStandardOutput = true, UseShellExecute = false
    })!;
    var report = extraction.StandardOutput.ReadToEnd();
    extraction.WaitForExit();
    if (extraction.ExitCode != 0 || JsonNode.Parse(report)?["selected"] is not JsonObject strategy)
        throw new InvalidDataException("No unique compatible strategy");
    return strategy;
}

static string Render(JsonObject strategy, int limit)
{
    var staged = strategy["chunkDestination"]!.GetValue<string>() switch {
        "private byte buffer" => true, "output" => false, _ => throw new InvalidDataException()
    };
    string ActionFor(string key) => strategy[key]!.GetValue<string>() switch {
        "append" when staged => "append pending to output, then ",
        "discard" when staged => "discard pending, then ",
        "direct" when !staged => "",
        _ => throw new InvalidDataException("Unknown transfer")
    };
    var target = staged ? "pending" : "output";
    return $"""
        { (staged ? "pending = new empty list of bytes" : "count = 0") }
        for each chunk in chunks:
            if {(staged ? "pending.Count" : "count")} + chunk.Length > {limit}:
                {ActionFor("onRejection")}return false
            append chunk to {target}{(staged ? "" : " and increment count by chunk.Length")}
        on interruption: {ActionFor("onInterruption")}propagate the same exception
        on normal completion: {ActionFor("onSuccess")}return true
        """;
}

record Rule(int Event, int Min, int Max, string Action)
{
    public override string ToString() =>
        $"{new[] { "Chunk", "End", "IOException" }[Event]}, inclusive total {Min}..{Max}: {Action}.";
}
