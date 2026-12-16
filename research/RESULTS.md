# Spike 1 · Can we retrieve capability from tests?

16 December 2026 · [Frozen exercise](SPIKE-01.md) · [Requests](requests.json) · [Source judgements](labels.json)

**Keep split names plus assertions as the baseline.** The extra extraction lost five of its eight comparisons with that baseline and gained none. It did help retrieve the development example. The difference matters.

## What we tested

Two independent agent sessions prepared the exercise. One had the packing README and domain areas. The other checked the proposals against the pinned source and tests. The questions and labels were committed before scoring. The small sample and single reviewer make this exploratory. It is not a customer study. The eight prompts in the previous pilot were excluded from the comparison.

Each of 12 new requests goes through five searches over the same 49 test records. Eight have plausible implementations, two reverse an existing policy and two have no known answer. Search puts tests in order. For each test, list its direct production calls in source order, then their callees. Keep the first three distinct declarations across results. A hit means at least one is on the reviewer's list. It does not mean the entire request is satisfied.

| Retrieval input | Supporting test in first three (7 labelled) | Relevant symbol in first three (8 labelled) | Request numbers with a symbol hit |
|---|---:|---:|---|
| StyloFlow BM25 + LucidRAG RRF | 4 | 3 | 3, 6, 8 |
| Split test name | 6 | 2 | 1, 12 |
| Name and assertions | 6 | 6 | 1, 3, 4, 8, 11, 12 |
| Whole test | 6 | 4 | 4, 8, 11, 12 |
| Extracted observations, name fallback | 2 | 1 | 12 |

Request 3 has an implementation but no direct test of the preference ordering. Request 6 has a related paging test that doesn't check the original interval endpoints. Request 9's test doesn't create a prior reservation. Separate the question “where should I look?” from “what was established?”. One general-purpose constructor can appear in many tests.

## Three useful failures

* **The original arrays example.** The extractor kept both writes between construction and the two checks. It improved the test rank from 21 with assertions to 8. The constructor fell from 2 to 45 because other high-ranked tests happened to use it. This is a development example, excluded from the eight. A symbol hit can be lucky.
* **Rota, request 9.** Every arm got the right test first. Every arm returned Period, CalendarDefinition and SqliteCalendarStore constructors. RotaSpace.FindBest and Fits appeared fifth and sixth. Setup dominates the first three results even with perfect test retrieval. Removing constructors wholesale would recreate the original arrays bug.
* **Contradictory rules.** Name plus assertions found a related test first on both reversed requests. The system offers leads only. All 12 requests remain unassessed for acceptance. That means no automatic false acceptances, but also no evidence of an automatic contract checker.

## What counts as an observation?

[Observation.cs](Observation.cs) follows local definitions and array writes through straight-line setup into a few common xUnit assertions. Source spans are line ranges in the test file identified by the parent record, pinned at packing f8e9ffd69bdd9392012ee71bb5e40112ba2f9544. We emitted 87 snippets for 30 tests. The other 19 fell back to the name. The extractor stops at unsupported control flow or standalone actions. Unsupported assertions may be skipped. It cannot establish helper effects or general alias safety. Each snippet describes an expectation, never an observed production trace.

The observation arm uses the best-scoring snippet for each test, without its name except on fallback. The test body and observation arms differ in wording, name inclusion and number of vectors. This rejects the specific extractor as a replacement. It doesn't isolate which choice hurt or rule out adding a second signal.

## An executable check

The original and deliberately changed C# geometry files compiled separately. Three unit cube offsets gave 100 and 110. A manual policy comparison rejected the conflicting middle bit and returned unknown when it was withheld. The mutant changes just one direction of one comparison. Agreement with an inclusive rule on three probes would be insufficient to certify that rule generally. The real packing test still detected the mutation. Z3 independently reported unsat on the original hand model and sat on the mutation.

## Reproduce

Run `sh run-spike.sh ../../mostlylucid.packing` with the prerequisites in the README. It builds and tests the pinned snapshot, regenerates a local index, checks the frozen inputs, scores every request and replays the geometry control. The 13th row is the array development example. Local rankings.json retains complete test and symbol orders, first relevant ranks, fallbacks and timings. Test IDs and declaration names are sensitive on private inputs. Keep this file local.

The pinned local model and exact cosine search use float32 blobs in a single SQLite table. A fresh run needs Ollama. Cached runs avoid inference. The initial query batch took 178 ms for 13 prompts. Names and assertions were already cached. Full tests and observations took about a second each to encode and prepare. The lexical timing includes a .NET process launch per request. These are diagnostics, not competitive throughput figures. See [the SQLite storage comparison](STORAGE.md) for isolated lookup timings.

**Decision.** Retire this extractor as the primary ranking strategy. Keep the counterexamples. Before comparing other models, test whether the code that produces an asserted value can be distinguished from unrelated setup.
