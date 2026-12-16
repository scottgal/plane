# Plane research notes

Plane is a research experiment in finding, combining and verifying existing source code. These notes collect the individual experiments behind [the idea](../README.md).

Run the examples below from this directory. From the repository root, run `cd research` first. Relative paths to other repositories assume they sit alongside Plane. The frozen protocol in SPIKE-01.md retains the original layout.

[Build a standalone salon client](intervals/README.md#can-a-salon-reuse-the-packing-result) from a previously verified packing expression and check which assumptions transfer.

## Can two kitchen cupboards touch?

[Four small models](intervals/index.py) of collision detection use integer endpoints on one axis. Each cupboard has positive width. Build [the table](intervals/rows.json) with Z3, then search it with Python alone. The commands below start in research/.

```sh
cd intervals
python3 index.py build > rows.json
python3 index.py allow < rows.json
python3 index.py reject < rows.json
python3 -m unittest
cd ..
```

Allowing contact selects strict and noSeparation. Rejecting contact selects inclusive. The oneSided comparison changes its answer when you swap the cupboards, so neither query accepts it. These are hand-written mathematical models. The [three-axis experiment](overlap.smt2) separately checks the packing rule with bounded origins and dimensions.

[Repeat the search from C#](intervals/README.md) using the actual three-axis packing predicate and controlled edits.

## Try a capability search

The [download experiment](fetch/composition/README.md#does-it-matter-when-the-consumer-looks) asks which implementations can satisfy a given caller. One caller cares whether the first read got everything. Another also needs accurate progress throughout the download. Run both offline searches with Python 3 and Z3 on your path.

```sh
python3 fetch/composition/phases.py SingleCopy
python3 fetch/composition/phases.py SingleCopy History
```

Seven of nine implementations satisfy the first request. Three satisfy both. The commands rebuild a small index from saved .NET experiments.

## Experiment index

[Run Plane Fetch](fetch/README.md) · [Small decision models on an RTX A4000](decision/README.md)

[Reader performance budgets](khloe/perf/README.md) · [Solver-generated stream faults](khloe/STREAM.md#generate-the-fault-from-observed-runs)

[Search the local repository corpus](corpus/README.md) with `python3 corpus/index.py FetchAsync --repo lucidrag`.

[Khloe · Generating C# and recovering the contract](khloe/README.md) · [Comparing reader probes](web/PROBES.md)

[Try the offline recipe lookup](web/REUSE.md) with `python3 web/retrieve.py web/publication.recipe.json`. If the evidence is stale, [refresh the affected checks](web/REFRESH.md) with `python3 web/check_retrieval.py web/state --refresh`.

[Distinguishing identical exceptions and reusing an earlier solution](web/ORIGIN.md)

[Deriving reader outcomes and testing generated glue](web/EFFECTS.md)

[Choosing an adapter from a recipe](web/PUBLICATION.md) · [Following the response limit across chunks](web/STATE.md)

## The original packing experiment

Can we find the smallest piece of existing code worth investigating for a Clean Tree recipe, starting with what its tests say it does?

Ask for “adjacent solids”. The lexical client misses it. The local vector search returns TwoCubesCanTouchButCannotOccupyTheSamePosition first. Follow the [test](https://github.com/scottgal/mostlylucid.packing/blob/f8e9ffd69bdd9392012ee71bb5e40112ba2f9544/tests/Mostlylucid.Packing.Tests/BoxPackingTests.cs#L12) through BoxPacking.Generate to [BoxGeometry.Overlaps](https://github.com/scottgal/mostlylucid.packing/blob/f8e9ffd69bdd9392012ee71bb5e40112ba2f9544/src/Mostlylucid.Packing/Spatial/BoxGeometry.cs#L35). The original test solves an entire packing problem. The useful candidate for a collision query is a predicate with two placed boxes as input. It still relies on validation, coordinate types and numeric semantics.

[Web fetch and cross-language derivation](web/README.md) · [Attribution and name normalisation](SPIKE-02.md)

[Current research question](SPEC.md) · [First spike results](RESULTS.md) · [SQLite and HNSW](STORAGE.md)

Run `sh run-spike.sh ../../mostlylucid.packing` for the complete first comparison. The original eight-query pilot below is separate.

## Run locally

Use .NET 10, Python 3 without optimisation, Git and Z3 on PATH. Only load trusted projects. MSBuild and tests can execute repository code. Keep indexes private as they include assertion source. From this directory run

    sh experiment.sh ../../mostlylucid.packing

This extracts two temporary snapshots from the local Git object store, runs the real tests, indexes the clean snapshot, checks retrieval and the SMT model, and verifies that a deliberate C# mutation fails the expected assertion. The script prints the retained working directory. To repeat searches set INDEX to the printed packing.index.json path. Generated indexes stay local and are ignored by Git.

    INDEX=/path/to/retained/packing.index.json
    dotnet run -c Release -- find "$INDEX" "cubes touch"
    python3 vectors.py "$INDEX" "adjacent solids"
    python3 vectors.py "$INDEX"

The last two commands require Ollama on loopback with embeddinggemma:latest installed. The last runs the benchmark. The Python probe computes cosine scores in memory and re-embeds on each run. No hosted inference or vector store. To index another restored xUnit project run

    dotnet run -c Release -- index /path/to/Tests.csproj other.index.json

The generic index describes source only. The packing-specific check matches test names to a fresh TRX. Never infer a passing result from presence in the index.

## What we used

* [Clean Tree 1](https://mostlylucid.net/blog/clean-tree-development) gives us requirements, contracts and verification obligations. [Part 2](https://mostlylucid.net/blog/clean-tree-development-part-2) asks how to discover existing implementations. This experiment stops at candidate discovery and one property check.
* [Roslyn](https://learn.microsoft.com/en-us/dotnet/csharp/roslyn-sdk/compiler-api-model) binds xUnit Fact and Theory methods to explicit method and constructor declarations up to two calls away. Cards retain assertions, paths, lines and SHA-256 hashes of declaration text. A path is a possible relationship. Test helpers, generated members, properties, dispatch, theory rows and data flow need more work. A green integration test cannot certify each callee.
* The lexical client uses StyloFlow.Retrieval.Core 2.8.2, the scorer family behind LucidRAG's BM25 adapter. [LucidRAG RrfFusion.cs](https://github.com/scottgal/lucidrag/blob/f4e48947db66dd5611c5053e2f1441435335d85b/src/Mostlylucid.DocSummarizer.Core/Scoring/RrfFusion.cs) is included unchanged with its licence. It fuses lexical rankings of names, assertions and symbols. Dense ranking is still a separate experiment.
* [EmbeddingGemma](https://huggingface.co/google/embeddinggemma-300m) via [Ollama](https://docs.ollama.com/api/embed), local digest 85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1. The script prints the digest so a changed model is visible.

## 16 December 2026 pilot

At packing f8e9ffd69bdd9392012ee71bb5e40112ba2f9544 all 49 tests passed. Invocations alone linked 48 methods. Adding constructors recovered ProblemCopiesAndCombinesDemands. All 49 now have at least one source link. That measures linkage, not attribution accuracy.

Eight hand-written requests, one intended test per request. Compare rows within the same corpus only. MRR averages the reciprocal rank of the intended test.

| Embedded text | Candidate tests | First | Top three | MRR |
|---|---:|---:|---:|---:|
| Split name | 49 | 3/8 | 5/8 | .515 |
| Name and raw assertions | 49 | 2/8 | 6/8 | .510 |
| Split name | 8 | 5/8 | 8/8 | .771 |
| Name and raw assertions | 8 | 7/8 | 8/8 | .917 |
| Name and hand-written property | 8 | 8/8 | 8/8 | 1.000 |

The eight property descriptions and requests were written together. This is a feasibility check with leakage risk. No general accuracy claim. An earlier formatting variant moved names into the title field when adding assertions and got only 4/8 top-three on 49. Keep the template fixed. The array mutation query slipped from rank 15 to 21 even in the controlled comparison. The mutation is in the test setup and action, outside the assertions.

## Can verification participate in retrieval?

Yes. Index a property as a searchable object. Keep a separate typed record stating what evidence supports it. Two synthetic opposing claims about face contact gave the wrong winner for both requests. “Allow boxes that just touch” scored inclusive .4814 versus strict .4674. “Reject” scored inclusive .4179 versus strict .4304. A high rank is useful for finding the comparison to investigate. Resolve the policy separately. The probe supplies the intended Boolean manually. It does not infer contracts from arbitrary text.

For valid axis-aligned boxes, the recipe requires positive shared extent on all three axes. The counterexample to the wrong policy is two unit cubes at (0,0,0) and (1,0,0). They share a face and must return false. Run z3 overlap.smt2. The first check asks whether the manually transcribed comparisons ever disagree with a min/max interval specification over signed 32-bit origins and positive 32-bit lengths. Z3 4.16 returned unsat. Sums fit the widened C# long. The second changes one comparison to inclusive and returns sat. The corresponding C# mutant changes the real test's conflict count from two to three.

This checks a mathematical model. A file hash pins the reviewed source but cannot prove the translation, compiler, validation or solver correct. The test catches one fault. Neither result verifies a complete packing algorithm.

## Further research questions

1. **Build an independent evaluation set first.** Have one reader describe requirements without test identifiers. Have another label all acceptable tests, the smallest relevant implementation and plausible wrong neighbours. Include missing capabilities, competing policies, exceptions and state changes. Hold out whole capability families and a second repository. Use StyloFlow's Bm25ScorerTests next, then LucidRAG's CodeSummarizer.Core.Tests. Never tune on held-out queries.
2. **Separate the representations.** For each test extract preconditions, action, observation and assertion, including setup assignments and exception expectations. Preserve exact spans. Split multi-claim tests and link several tests to one operation. Mark inferred descriptions as hypotheses. Keep source-only candidates visible with unknown evidence. Compare name, source, assertion, full test, property and counterexample vectors using the same corpus. Compare against lexical retrieval and fuse independent rankings with LucidRAG RRF. Keep raw ranks so a change is explainable.
3. **Add executable behaviour.** Replay a common set of typed probes against compatible implementations. Store a vector of outcomes such as disjoint, touching, intersecting, contained and invalid input. Keep unknown distinct from false. Compare these fingerprints separately from prose embeddings. An incompatible result rules out a candidate for that requirement. Finite agreement leaves other inputs open. [COSAL](https://arxiv.org/abs/2106.09173) is a precedent for combining static and behavioural signals. [CoIR](https://arxiv.org/abs/2407.02883) motivates evaluating different retrieval tasks separately.
4. **Make evidence a gate.** Store predicate, input domain, required outcome, assumptions, implementation and dependency hashes, test revision, environment, check type, artefact and counterexample. Distinguish supported, contradicted and unknown. Unknown remains searchable but cannot satisfy a mandatory obligation. Recheck after dependency or assumption changes. Next proof experiment translates a deliberately restricted Roslyn operation subset including widening conversions, rejects unsupported syntax and replays solver witnesses against compiled C#.
5. **Decide what earns its place.** Measure top-three recall, MRR, wrong-policy acceptance, abstention on missing evidence, indexing time, warm latency and bytes per test. Require zero accepted known contradictions. Keep dense search only if held-out recall improves over lexical search within the agreed cost budget. Try [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) as a challenger before training anything. Reuse LucidRAG's IEmbeddingService and cache keyed by model, template and content once the representation earns it. Exact search is sufficient for this pilot.
6. **Return to the recipe.** Compare the predicate plus validation and types with taking the whole package. Compile the isolated candidate, rerun independent checks and account for the adapter, licence and dependencies. If the smaller version loses an invariant, expand the boundary or keep the package. Only then consider indexing a verified composition.
