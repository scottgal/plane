# Does the compiled guard still mean the same thing?

Run `sh khloe/il/run.sh` from Plane's root. It requires the .NET 10 SDK, Z3, Python 3 and access to the DotNetProve 0.1.6 NuGet package. The tool goes into a temporary directory. [Replay](https://github.com/OnurGumus/DotNetProve/blob/main/docs/cli.md#replay-counterexamples) executes code, so this fixture accepts only the reviewed local snapshot.

Khloe recovers the limit from the recognised guided reader and emits a [new reader](Candidate.cs.txt) with the size decision factored into a helper. The method actually calls that helper. The original model answer and the asynchronous LucidView projection are separate artefacts.

Roslyn checks the source shape. [DotNetProve](https://onurgumus.github.io/DotNetProve/) checks properties of the compiled IL with Z3. The two layers share a solver. The useful difference is the input to verification. Our original recurrence uses mathematical integers. The compiled method adds two Int32 values.

## Results for the pinned recipe

[The specs](Specs.cs.txt) use remaining capacity as an independent oracle. The count must start between zero and 10 MiB inclusive and the chunk must contain 1 through 8,192 bytes.

| Obligation | Observation |
|---|---|
| Reject agrees with the remaining capacity test | Proved under the bounds |
| An accepted addition preserves the count bounds | Proved under the bounds |
| Exactly one decision applies and each row is reachable | Proved for the supplied event model |
| Reject allocates no managed objects | Proved for the helper only |
| Replace greater-than with greater-than-or-equal | Refuted and replayed at exactly 10 MiB |
| Remove the upper bound on the running count | Refuted and replayed with Int32 overflow |
| Rejection leaves a fresh destination empty | Skipped on the jagged array input |

The [recorded run](observed.json) includes a digest of the assembly used for both verification and 72 passing behavioural checks. The verifier returns a nonzero status. The experiment requires the exact mix of results and both confirmed replays. A successful script means we reproduced those observations. The publication obligation remains open.

The overflow witness matters because the bounded proof depends on an invariant. We established that the arithmetic step preserves the invariant from a valid state. We still need evidence that the real iterator respects the length contract, the list grows as assumed and the caller cannot observe partially published data. Keep the runtime probes.
