# Plane Fetch

Keep a local copy of each document in a trusted manifest. Run with the .NET 10 SDK from the Plane root.

```sh
dotnet run --project fetch -c Release -- fetch/example.json ./downloads
```

Run again to refresh. The example fetches two public DotNetProve documents. Each entry takes a flat filename, an HTTP or HTTPS URL and an optional 64-digit hexadecimal `sha256` supplied by the caller. The program reports one JSON outcome per file. Exit codes are 0 for complete success, 1 for a failed download and 2 for invalid input. A failed item does not stop later downloads.

Use a dedicated output directory and a single writer. A successful download replaces the named file. Hidden metadata keeps a URL hash, content digest and optional ETag. Only a matching local digest and strong validator enable conditional requests. Unpinned downloads establish a local digest for future checks. They do not authenticate the source.

## Where the recipe ends

Khloe recognises the staged reader family and checks the extracted Python publication policy. A new C# template implements the recipe limit, chunk size and file staging. It computes SHA-256 while streaming to a temporary sibling. The application checks completion, declared length when supplied, and any requested digest before renaming the closed file. HTTP handling, metadata, filenames and the file template itself are authored code. The decision model does not control publication.

Only HTTP 200 publishes a new file. Redirects are disabled. A conditional 304 preserves the local file. Each item gets a 30-second cancellation budget. The 10 MiB cap applies to received body bytes. This spike assumes a trusted manifest and filesystem. It does not protect against another writer, clean up after process crashes or provide transactional updates across the batch.

## Reproduce

`sh fetch/check.sh` regenerates the checked-in reader and checks for drift, runs a local HTTP fixture, then adds four DotNetProve specs to a temporary build of the same sources. This requires Python 3, Z3 and the packages used by Khloe and DotNetProve. The proofs cover arithmetic and the publication predicate. HTTP behaviour, hashing, disposal and replacement are covered by examples, outside those proofs.

## .NET 11 NativeAOT

The same manifest and output format work with the native executable. The client uses generated System.Text.Json metadata with reflection disabled. Khloe, Roslyn, Python, DotNetProve and the model service are development tools. None ships with the executable.

From the repository root on Apple Silicon with Xcode tools and the .NET 11 SDK installed, run:

```sh
sh fetch/native.sh
fetch/bin/Release/net11.0/osx-arm64/publish/plane-fetch fetch/example.json ./downloads
```

The script picks an SDK 11 host from ~/.dotnet or PATH. Set DOTNET11 to the path of the desired dotnet executable to override it. The script builds for the current host, tests both managed and native .NET 11 clients with Python 3 and compares fresh processes. To publish alone, use the .NET 11 host:

```sh
dotnet publish fetch/Fetch.csproj -c Release -r osx-arm64 -p:NativeClient=true -warnaserror
```

Run `sh fetch/check.sh --native` for the full comparison. This also needs a default .NET 10 SDK for Khloe and the pinned verification tool. DotNetProve checks separate proof builds using the corresponding CoreLib. These IL results do not prove the final machine code. Test the native binary independently on each target.

### First host result

[Ten measured launches per build](osx-arm64.json) on an Apple M5 gave a median 11.0 ms native and 53.6 ms managed. Each process fetched a tiny loopback response into a fresh directory. The measurement includes launch, HTTP, hashing, file writes and exit. The script alternates order and excludes one warmup per build. This is a local CLI comparison with warm filesystem caches. It cannot predict internet download speeds.

The 5,809,368-byte Arm64 executable ran alone in a temporary directory and refreshed the two live HTTPS examples. The macOS linker reported missing Swift module debug metadata and a duplicate debug map entry. Native debugging may have incomplete symbols. The local build is not notarised for distribution.

### Windows x64

Use PowerShell 7.3+, Python 3, the .NET 11 SDK and Visual Studio C++ build tools. The separate proof run also needs the .NET 10 runtime for DotNetProve 0.1.6.

```powershell
pwsh -NoProfile -File fetch/native.ps1
pwsh -NoProfile -File fetch/prove.ps1
./fetch/bin/Release/net11.0/win-x64/publish/plane-fetch.exe fetch/example.json ./downloads
```

[Ten launches per build](win-x64.json) on a Ryzen 9 9950X gave a median 25.6 ms native and 87.1 ms managed for the same one-document loopback task. Both passed the publication suite. The unsigned 4,885,504-byte executable published both live HTTPS documents and reported both unchanged on a second run. All four IL checks passed against .NET 11.0.1 CoreLib. Compare builds within each host because the hardware and runtime patches differ.

### Can a recipe select a native build?

[Replay the buffer experiment](trial/README.md) to see which generated fetch client fits a staging allocation budget and how to export the measured binary.

### Do verified components compose?

[The publication experiment](composition/README.md) keeps both predicates intact and breaks their connections. All four component checks pass in each build. The parent catches three different errors.
