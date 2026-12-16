# Khloe · Can we get the same contract back?

[Generating a missing guard from a contract](gap/README.md) compares two local models with and without retrieved IL evidence.

[Checking the compiled guard with DotNetProve](il/README.md) adds IL verification and counterexample replay.

[Specialising a real LucidView reader](STREAM.md) tests which guarantees survive a different read size.

Suppose Plane needs a C# reader and the available catalogue only contains Python. Can a generator fill that gap? The test of reversibility is whether we can recover the same decisions from the resulting source. Variable names and formatting can disappear.

Run `sh khloe/run.sh` from Plane's root with .NET 10 and Z3 on PATH. This replays four inspected snapshots without a model. The failing examples are regression tests.

## One recipe, two directions

[Plane's publication recipe](../web/publication.recipe.json) gives us a limit, chunk domain, output policy and signals. Khloe supports one mapping to a C# signature. OSError becomes IOException and the destination is an existing List of bytes. The caller supplies stable chunks and an infallible sink. The adapter adds single-pass reading, preservation of prior bytes and immediate rejection. Those details need agreement before generation.

1. Translate that policy into four [decisions](contract.txt). Z3 asks whether any allowed event and total matches zero or multiple rows. A missing interruption row, duplicate rule and off-by-one gap each fail this check.
2. Give the contract to a local model. Withhold the source, test harness and reference output. The model can also receive feedback or a proposed state representation.
3. Inspect each answer before compiling it. [The harness](Checks.cs.txt) exercises nine lengths, two chunk layouts, normal or interrupted input and two initial destination states. It observes the destination between reads and checks exception identity, excess reads and the actual bytes.
4. [Read the code back](StagedReader.cs) using Plane's existing Roslyn [symbol normalisation](../Normalise.cs). Match one private-buffer strategy, reduce equivalent comparisons to the same inclusive limit and regenerate the [decision table](recovered.json). Unknown shapes stay unresolved. The emitter gives us a deterministic control for this known strategy.

| Candidate | Passed | What happened |
|---|---:|---|
| [Contract alone](first.txt) | 8/72 | Wrote directly to the caller and checked the old output length |
| [With failure feedback](second.txt) | 8/72 | Included the next chunk in the comparison but still published early |
| [With a private staging strategy](guided.txt) | 72/72 | Kept output private until normal completion |
| [Deterministic emitter](emitted.txt) | 72/72 | Same recognised behaviour without a model call |

The [guidance](state.txt) supplied most of the algorithm. That matters. For this known shape we can emit C# directly. The open question is whether a model can propose a missing strategy and earn acceptance through independent checks.

The round trip survives renamed parameters and locals and a change from `> N` to `>= N + 1`. Moving the boundary by one changes the recovered limit. Altering the rejection result or publishing directly fails recognition. The 8,192-byte input bound cannot be recovered from these methods. We keep it as an assumption. Z3 checked the partition only. Matching a narrow template and passing finite tests do not prove arbitrary C# equivalent. Both directions share the mapping and can share a mistake.

## Repeat generation

Run `dotnet run --project khloe -- generate`, `repair` or `guided` from the repository root. These send the prompt to local Ollama with qwen2.5-coder:3b, seed 42 and temperature zero. Repair uses the saved first answer and [observations](feedback.txt). Guided starts again from the contract plus the strategy. Responses go to standard output. Fresh answers may differ. The replay script accepts only inspected snapshot hashes. Compilation runs locally without a sandbox.

## Related work

[Microsoft Spec#](https://www.microsoft.com/en-us/research/project/spec/) explores contracts and verification around C#. [CS-FV](https://www.nuget.org/packages/CsFv.SmtGen/12.22.0) describes a Roslyn and SMT approach worth testing on these examples. We haven't evaluated its coverage of iterators or exceptional exits. [Stanford's Clover](https://sail.stanford.edu/blog/clover/) checks consistency between code, specifications and documentation in several directions. Our deliberately small experiment asks which facts survive a round trip through one normal form.

## Can Plane recover the staging decision?

Run `python3 web/strategy.py` to follow the destination of each write in eight existing Python adapters. Two distinct control flows (conditional commit and early return) have the same transfer policy. Both buffer privately, publish on success and discard on either failure. Dynamic dispatch remains unresolved. A recipe asking only for visible prefixes on both failures leaves direct writes and publication in a finally block ambiguous. In that case we abstain.

Using the original contract and local model settings, `dotnet run --project khloe -- transfer` supplied just the extracted strategy as JSON. The [answer](transferred.txt) was byte-identical to the first failure, 8/72. The `steps` command renders the transfers into a hand-written loop template first. The [ordered steps](steps.txt) supplied the running count and comparison in addition to the transfer decisions. That [answer](steps-response.txt) passed 72/72. This comparison changes the level of detail as well as the format. One run cannot isolate the effect of JSON.

The response cleared its private buffer on rejection. We extended the recogniser after seeing it to allow that exact operation on the fresh local buffer. Clearing the caller's output or publishing on rejection still fails recognition. The replay compares recovered C# transfers with fresh Python analysis. It checks the supported templates only. No source or earlier answer is included in the two transfer prompts.
