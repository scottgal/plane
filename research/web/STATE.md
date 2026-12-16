# When the same comparison means two different things

Run `sh web/run.sh ../../lucidrag` from `research/`. The [original experiment](README.md) extracted a comparison from a reader we chose by hand. This experiment asks what went into that comparison. All changes to LucidRAG happen in a temporary archive of f4e48947db66dd5611c5053e2f1441435335d85b.

Imagine asking Plane for a web fetch that limits the response to 10 MiB. Which implementation do you want?

```csharp
totalRead += bytesRead; // LucidRAG
totalRead = bytesRead;  // alternative used in the experiment
```

Take either line, then apply exactly the same check. Throw if totalRead exceeds 10,485,760. The old comparison has the same ID in both cases. The second counter can never exceed the 8,192-byte read buffer. It will happily take the entire response.

## What the index can now say

```sh
dotnet run -c Release -- stream ../../lucidrag/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs ReadContentWithLimitAsync
```

[StreamRule.cs](../StreamRule.cs) starts from a named method and binds its read, local counter, update, guard and write with Roslyn. We still select the method. The counter name is no longer an input. Plane records the value carried across iterations separately from file hashes and source line numbers. It counts the separate decompression guard without translating it.

The [two records](state/trace.json) have different IDs. Renaming locals or spelling the addition out preserves the cumulative contract. Unsupported transformations, a conditional update and writing before the guard return unknown. These rules cover a narrow syntax and type pattern. A matching method elsewhere still needs review of its input, output and other effects.

## Try to break it

[Z3 checks](prove.py) compare the counter with a separately specified remaining budget. Start at zero with 10 MiB available. On each successful read, the next chunk must fit in the remaining budget. After acceptance the new counter plus the remaining budget must still equal 10 MiB. Z3 finds no violating step for the [original model](state/original.smt2). The [replacement model](state/control.smt2) fails. Lowering the requested limit by one byte also exposes a disagreement with the original.

A failed induction step alone doesn't establish a reachable failure. We compiled both versions and supplied exactly the same bytes via a non-seekable stream. Four sizes, three chunk patterns and two implementations gave 24 comparisons with their generated Python counterparts. All agreed on the outcome and number of successful reads. Both accepted zero, one byte below the limit and the exact limit.

| Read sizes repeating, in bytes | Reads for 10 MiB + 1 | Cumulative | Replacement | Python cumulative sink before rejection |
|---|---:|---|---|---:|
| 8192 | 1,281 | Reject | Accept | 10,485,760 |
| 4093 | 2,562 | Reject | Accept | 10,482,173 |
| 1, 8192, 500, 7171 | 2,644 | Reject | Accept | 10,478,933 |

The [Python reader](state/original.py) comes from a template parameterised by the extracted transition. It checks a chunk before writing it. It cannot recall a prefix it has already written. The loopback HTTP check stages that prefix privately and publishes only a successful response. LucidRAG similarly uses a private memory stream. A caller passing a public output sink would get a different guarantee.

The model covers positive reads of up to 8,192 bytes, with end of input represented by termination. It projects only the size decision. The proof assumes the extracted model, successful I/O and a zero starting count. It doesn't certify the C# compiler, network stack, arbitrary helper calls, other failure paths or the entire fetcher.

## What changes when the recipe changes?

[The visibility experiment](visibility.py) reuses the same generated reader without changing a line. It supplies either a public in-memory sink or a private buffer copied to the public sink on success. The [evidence](state/visibility.json) pins the shared reader by hash.

| Outcome | Direct, public bytes | Staged, public bytes |
|---|---:|---:|
| Successful six-byte response | 6 | 6 |
| Read error after three bytes | 3 | 0 |
| Rejection one byte over 10 MiB | 10,485,760 | 0 |

A request for a bounded response can use the same size check in both cases. A request for no partial publication on read failure rules out the direct composition. The evidence belongs to the composition. It says nothing about failures during publication itself, concurrent readers or crash recovery.
