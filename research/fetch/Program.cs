using System.Net;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Serialization;

if (args is not [var manifest, var directory])
{
    Console.Error.WriteLine("Usage: plane-fetch MANIFEST.json OUTPUT_DIRECTORY");
    return 2;
}
var json = FetchJson.Default;
Job[] jobs;
try
{
    jobs = JsonSerializer.Deserialize(await File.ReadAllTextAsync(manifest), json.JobArray) ?? [];
    if (jobs.Length == 0 || jobs.Any(j => j is null || !j.Valid()) ||
        jobs.Select(j => j.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count() != jobs.Length)
        throw new InvalidDataException("Expected unique filenames, HTTP(S) URLs and optional SHA-256 digests");
    Directory.CreateDirectory(directory);
}
catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException or InvalidDataException)
{
    Console.Error.WriteLine(e.Message);
    return 2;
}

using var client = new HttpClient(new SocketsHttpHandler { AllowAutoRedirect = false, UseCookies = false });
client.DefaultRequestHeaders.UserAgent.ParseAdd("PlaneFetch/0.1");
var failures = 0;
foreach (var job in jobs)
{
    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(30));
    Outcome outcome;
    try { outcome = await FetchAsync(job, timeout.Token); }
    catch (OperationCanceledException) { outcome = new("timeout"); }
    catch (HttpRequestException) { outcome = new("transport-error"); }
    catch (Exception e) when (e is IOException or UnauthorizedAccessException) { outcome = new("io-error"); }
    Console.WriteLine(JsonSerializer.Serialize(new Report(job.Name, outcome.Status, outcome.Digest), json.Report));
    if (outcome.Status is not ("published" or "unchanged")) failures++;
}
return failures == 0 ? 0 : 1;

async Task<Outcome> FetchAsync(Job job, CancellationToken token)
{
    var target = Path.Combine(directory, job.Name);
    var meta = Path.Combine(directory, "." + job.Name + ".json");
    var urlKey = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(job.Url)));
    using var request = new HttpRequestMessage(HttpMethod.Get, job.Url);
    Cache? prior = null;
    if (File.Exists(meta) && File.Exists(target))
    {
        try { prior = JsonSerializer.Deserialize(await File.ReadAllTextAsync(meta, token), json.Cache); }
        catch (JsonException) { /* Ignore a corrupt cache hint. */ }
        if (prior?.UrlKey == urlKey && job.Matches(prior.Digest) &&
            EntityTagHeaderValue.TryParse(prior.Tag, out var tag) && !tag.IsWeak && tag.Tag != "*")
        {
            await using var input = File.OpenRead(target);
            if (input.Length <= Download.Limit &&
                Convert.ToHexStringLower(await SHA256.HashDataAsync(input, token)) == prior.Digest)
                request.Headers.IfNoneMatch.Add(tag);
        }
    }
    using var response = await client.SendAsync(request, HttpCompletionOption.ResponseHeadersRead, token);
    if (response.StatusCode == HttpStatusCode.NotModified && request.Headers.IfNoneMatch.Count > 0)
        return new("unchanged", prior!.Digest);
    if (response.StatusCode != HttpStatusCode.OK) return new($"http-{(int)response.StatusCode}");
    var length = response.Content.Headers.ContentLength ?? -1;
    if (length > Download.Limit) return new("oversize");
    var stage = Path.Combine(directory, "." + Guid.NewGuid().ToString("N") + ".part");
    try
    {
        (bool Complete, int Bytes, string Digest) result;
        await using (var output = new FileStream(stage, FileMode.CreateNew, FileAccess.Write, FileShare.None, 8192, true))
        await using (var source = await response.Content.ReadAsStreamAsync(token))
            result = await Download.StageAsync(source, output, token);

        if (!Download.CanPublish(result.Complete, result.Bytes, length, job.Matches(result.Digest)))
            return new(!result.Complete ? "oversize" : !job.Matches(result.Digest) ? "digest-mismatch" : "truncated");
        token.ThrowIfCancellationRequested();
        File.Move(stage, target, overwrite: true);
        try
        {
            var entry = new Cache(urlKey, response.Headers.ETag?.ToString(), result.Digest);
            await File.WriteAllTextAsync(stage, JsonSerializer.Serialize(entry, json.Cache));
            File.Move(stage, meta, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Console.Error.WriteLine($"Cache metadata unavailable for {job.Name}");
        }
        return new("published", result.Digest);
    }
    finally { File.Delete(stage); }
}

record Job(string Name, string Url, string? Sha256)
{
    public bool Matches(string digest) => Sha256 == null || Sha256.Equals(digest, StringComparison.OrdinalIgnoreCase);
    public bool Valid() => Name is { Length: > 0 and <= 120 } && char.IsAsciiLetterOrDigit(Name[0]) &&
        Name.All(c => char.IsAsciiLetterOrDigit(c) || c is '.' or '_' or '-') &&
        !Name.EndsWith('.') && Uri.TryCreate(Url, UriKind.Absolute, out var uri) &&
        uri.Scheme is "http" or "https" && uri.UserInfo.Length == 0 &&
        (Sha256 == null || Sha256.Length == 64 && Sha256.All(char.IsAsciiHexDigit));
}
record Cache(string UrlKey, string? Tag, string Digest);
record Outcome(string Status, string? Digest = null);

record Report(string Name, string Status, string? Digest);

[JsonSourceGenerationOptions(JsonSerializerDefaults.Web, UnmappedMemberHandling = JsonUnmappedMemberHandling.Disallow)]
[JsonSerializable(typeof(Job[]))]
[JsonSerializable(typeof(Cache))]
[JsonSerializable(typeof(Report))]
partial class FetchJson : JsonSerializerContext;
