# Can retrieved proof evidence help fill a missing guard?

The old [IL checks](../il/README.md) established a fixed limit under bounds. A caller now supplies the limit. [The new recipe](recipe.json) covers every combination of three signed Int32 inputs, including negative values and a sum larger than Int32.MaxValue.

I supplied the contract, interface, search terms and short descriptions of the old checks. SQLite FTS5 retrieves the bounded proof and two replayed counterexamples, one about equality and one about overflow. Generation sees either the contract alone or the contract plus these three observations. The query excludes the new results even during replay. Neither prompt includes the old source or the test oracle.

## What happened?

| Local model | Evidence | Errors in 1,000 cases | Compiled predicate |
|---|---|---:|---|
| Qwen2.5 Coder 3B | None | 0 | Proved |
| Qwen2.5 Coder 3B | Retrieved | 0 | Proved |
| Qwen3.5 0.8B | None | 176 | Refuted |
| Qwen3.5 0.8B | Retrieved | 314 | Refuted |

[The larger model](answers.json) widened the operands before addition. It omitted an explicit negative-limit check. That's fine. Once both operands are nonnegative their sum exceeds any negative limit. [The smaller model](small.json) missed negative lengths and could overflow.

[The fixture](Program.cs.txt) checks a Cartesian grid using decimal arithmetic. DotNetProve checks the compiled expression against a remaining-capacity rule. Its built-in replay worker was inconclusive here, so the runner passes each witness directly to the same compiled .NET 11 fixture and requires a disagreement. [Recorded evidence](observed.json) includes the failures.

One sample per prompt per model gives no evidence that retrieval improved generation. The useful result is that a second request can retrieve an accepted implementation without another model call. The index also preserves why alternatives failed. This is lexical retrieval with curated metadata. The experiment leaves semantic ranking and automated contract extraction open.

## Replay from Plane's root

Use Python 3 with SQLite FTS5, .NET 10 for DotNetProve 0.1.6 and the .NET 11 SDK for the fixture. The native integration also needs the local NativeAOT toolchain. Tested on macOS Arm64.

```sh
python3 khloe/gap/lookup.py 'overflow' refuted
python3 khloe/gap/lookup.py 'negative' proved
python3 khloe/gap/check_gap.py
sh khloe/gap/run.sh
python3 khloe/gap/reuse.py
sh khloe/gap/native.sh
```

The runner expects the recorded mix of positive and negative outcomes and prints a fresh report. Reuse reads the checked-in report, validates its inputs, checks the exact recipe and reviewed expressions, and requires both a proof and zero runtime mismatches. It takes the first eligible candidate in fixture order. Historical matches alone cannot qualify. These are trusted local records.

The native experiment wires that expression into a temporary copy of Plane Fetch, binds the original limit, publishes and exercises the loopback suite. The IL result applies to the guard in the proof assembly. The native run tests a composition. Neither establishes a proof of HTTP or storage behaviour.

To sample again with local Ollama, run the following separately and review the responses before changing any fixture. The recorded answers are compiled only during replay. The wrapper strips an optional leading arrow.

```sh
python3 khloe/gap/lookup.py --generate qwen2.5-coder:3b
python3 khloe/gap/lookup.py --generate qwen3.5:0.8b
```

## Can the smaller model repair its own code?

For each failed 0.8B answer I replayed its original prompt and answer and told the model the answer was wrong. Only the guided arm received one extra line with its own confirmed failing input and the expected and actual results. The model digest, seed, temperature, output limit and thinking setting stayed fixed. Both arms saw the same historical context as their respective first attempt. The verifier and grid stayed hidden.

| Starting point | Retry | Fixed original input? | Errors / 1,000 | IL |
|---|---|---|---:|---|
| Plain, 176 errors | Unguided | Could not compile | N/A | CS0023 before verification |
| Plain, 176 errors | With witness | Yes | 264 | Refuted |
| Historical evidence, 314 errors | Unguided | Yes | 202 | Refuted |
| Historical evidence, 314 errors | With witness | No | 314 | Refuted |

[One answer](retries.json) changed greater-than to less-than-or-equal. An overflowing sum now produced the desired answer on that input. Even an empty read at a zero limit would fail. The other guided retry repeated the original expression. Two pairs tell us little about models in general. Neither repair earned reuse.

### Can the same evidence eliminate alternatives directly?

I supplied a small family of 64 expressions. Each can check any subset of the three inputs for negativity, choose Int32 or widened addition, and use one of four comparisons. This deliberately includes a solution. It tests selection within a known family.

The harness compiles and checks the family in one batch. It simulates a sequential search by exposing only the first remaining expression's proof result and replaying a refutation against all survivors. The hidden grid never ranks candidates. Each [recorded triple](repair-results.json) is count, length, limit.

The first historical witness eliminated 32 candidates. The second eliminated none. Four further witnesses left 12 candidates. The first survivor then passed the proof and all 1,000 cases.

```csharp
count < 0 || length < 0 || (long)count + length > limit
```

The remaining 11 did not need to win or fail for selection to stop. A fresh NativeAOT macOS Arm64 build using the selected expression also passed the fetch suite. The experiment leaves the default client untouched.

```sh
python3 khloe/gap/test_repair.py
sh khloe/gap/repair.sh
sh khloe/gap/native.sh --repair
```

Replay uses the reviewed snapshots and the prerequisites above. To sample again, run `python3 khloe/gap/repair.py` separately with the original model in local Ollama. Review the resulting expressions before compiling them.
