# Can Plane find the publication boundary?

[Deriving reader outcomes and testing generated glue](EFFECTS.md)

A recipe asks for the verified size check and one more property. If a read fails after returning some bytes, the caller's output must remain unchanged. [The previous experiment](STATE.md) supplied the publication policy by hand. This spike asks which parts we can infer.

## Follow the handoff in LucidRAG

From `research/`, run:

```sh
dotnet run -c Release -- publication ../../lucidrag/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs ReadContentWithLimitAsync
```

[Roslyn analysis](../Publication.cs) finds a fresh local MemoryStream on line 751, the write on 768 and the return of its byte array on 771. It follows the call back to [FetchWithSecurityAsync](https://github.com/scottgal/lucidrag/blob/f4e48947db66dd5611c5053e2f1441435335d85b/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs#L735). That method awaits the array before passing it to ProcessResponseAsync. A read exception prevents this particular handoff. The compiled reader also propagated an interruption after the first three bytes.

The method is still a manual starting point. The analysis checks one path in a single source file. It makes no claim about other effects, other files or what the next method does. A rename preserves the result. An alias, a buffer supplied to the constructor or an indirect handoff is outside the supported grammar and returns unknown.

## One fragment, eight callers

The [Python analyser](publication.py) reads the syntax of [eight hand-written adapters](callers.py) without running them. It tracks which names and bound methods refer to the same buffer. It follows three outcomes of the same reader through branches, exceptions and finally blocks. It assumes an initially empty public bytearray, a distinct input, and at least one successful nonempty chunk before the outcome. A visible result means *some* bytes, not necessarily a complete response. These are final sink states, not observations by concurrent readers.

The [recipe](publication.recipe.json) requires visible bytes on nonempty success and no public bytes after either failure. An unknown cannot fill a mandatory slot. The analyser picked two candidates before running the adapters.

| Adapter | Late size rejection | Interrupted read | Recipe |
|---|---:|---:|---|
| Direct write | 10 MiB | 3 bytes | Reject |
| Publish on success | 0 | 0 | Match |
| Publish after any normal return | 10 MiB | 0 | Reject |
| Publish in finally | 10 MiB | 3 bytes | Reject |
| Local alias of output | 10 MiB | 3 bytes | Reject |
| Return early on rejection | 0 | 0 | Match |
| Publish on success and in exception handler | 0 | 3 bytes | Reject |
| Dynamic method lookup | 10 MiB | 3 bytes | Unknown |

All eight published the six-byte success case. The static predictions agreed with 21 observed outcomes. The remaining three were deliberately unresolved. These examples were built for the analyser and are regression tests, not an accuracy estimate on unseen projects.

## Assemble and exercise the result

The harness chooses the shorter matching adapter by source length as a deterministic tie-break. It combines that source, the derived reader and a small binding into [assembled.py](state/assembled.py). Only the selected code goes into the file. The [evidence](state/publication.json) records both matches, the recipe, source hashes and the execution results.

```python
from runpy import run_path
read_checked = run_path('web/state/assembled.py')['read_checked']

output = bytearray(b'prior')
assert read_checked([b'abc', b'def'], output)
assert output == b'priorabcdef'
```

The isolated solution passed the same three checks. Loopback HTTP responses without a length header then exercised zero, exactly 10 MiB and one byte over. The oversized response left an existing output prefix intact. HTTP transport is supplied by the harness. Both the HTTP client and the staging buffer cost resources. No crash, cancellation, concurrency or publication-failure guarantee follows from this check.

Reproduce everything with `sh web/run.sh ../../lucidrag`. For just this step, build Plane and run `python3 web/check_publication.py web/state ../../lucidrag/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs` against the pinned checkout. This executes trusted local fixtures and regenerates the two tracked output files.
