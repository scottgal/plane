# Can we derive part of a web fetch from LucidRAG?

[Following the response limit across chunks](STATE.md)

Run `sh web/run.sh ../../lucidrag` from `research/` with .NET 10, Python 3 and Z3. It uses a local Git archive of [LucidRAG f4e4894](https://github.com/scottgal/lucidrag/tree/f4e48947db66dd5611c5053e2f1441435335d85b), restores the test project, runs the WebFetcher tests, builds a Plane index and retains the experiment in a temporary directory. Use trusted projects only. The Python fixture requests only its own loopback server.

## Where the machine needed help

The index contained 175 test methods, 84 with a production call. Keyword search for “fetch a web page with http” found two exception tests ahead of the invalid URL test. Following Assert.ThrowsAsync in the latter reaches WebFetcher.FetchAsync. The normal two-hop index doesn't reach the stream reader. I picked [the response byte guard](https://github.com/scottgal/lucidrag/blob/f4e48947db66dd5611c5053e2f1441435335d85b/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs#L761), its operand and its meaning manually.

## A small round trip

1. [Roslyn](../Guard.cs) reads one supported guard from source. It resolves the local's integer type and evaluates the constant. The source file hash, original spellings and location stay in the [evidence record](derived/guard.json).
2. [The normaliser](derive.py) projects the guard into a decision over one nonnegative 64-bit count. Throwing rejects the count. Falling through passes this check only. The contract ID hashes canonical JSON, excluding source spelling. Keep the semantic role and adapter mappings alongside it. An identical threshold on another quantity does not make it a response policy.
3. A tiny synthesiser tries four comparison operators with the extracted constant. Z3 challenges each expression against the negated rejection condition. Strict less-than fails at 10,485,760. Less-than-or-equal survives. See the [solver query](derived/check.smt2) and [generated Python](derived/policy.py).
4. A Python AST reader maps the result back into the same contract. Renaming the C# method, local and limit or the Python parameter preserves the ID. So does changing integer `> N` to `>= N + 1` for this bound. Changing the boundary by one changes the ID.
5. [The C# replay](Replay.cs.txt) invokes LucidRAG's compiled private reader with in-memory HTTP content. [The hand-written Python adapter](fixture.py) uses a real local HTTP response without a length header and calls the generated predicate before retaining each chunk.

| Byte count | C# | Python |
|---:|---|---|
| 0 | accept | accept |
| 10,485,759 | accept | accept |
| 10,485,760 | accept | accept |
| 10,485,761 | reject | reject |

The solver establishes equivalence within the stated arithmetic model. Extraction, mapping the throw to rejection, and interpreting the counter as cumulative response bytes are assumptions. Four executions check the adapters on specific examples. Plane didn't derive networking, cancellation, redirects, content validation, decompression behaviour or the whole WebFetcher. The generated predicate alone is insufficient for arbitrary URLs.

[WIT](https://component-model.bytecodealliance.org/design/wit.html) describes cross-language interfaces. [Syntax-guided synthesis](https://sygus.org/) supplies the idea of restricting the implementation language so we can search it. Plane uses a four-candidate enumeration and Z3, with no general SyGuS frontend.
