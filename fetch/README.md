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
