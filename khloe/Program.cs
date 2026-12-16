using System.Diagnostics;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;

if (args.Length != 1 || args[0] is not ("contract" or "generate" or "repair" or "guided" or "roundtrip" or "emit" or "test"))
    throw new ArgumentException("Run from Plane root with contract, generate, repair, guided, roundtrip, emit or test");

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
        recovered, assumedMaxChunk = cap, decisions = Decisions(recovered.Limit)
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

record Rule(int Event, int Min, int Max, string Action)
{
    public override string ToString() =>
        $"{new[] { "Chunk", "End", "IOException" }[Event]}, inclusive total {Min}..{Max}: {Action}.";
}
