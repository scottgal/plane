# Which bit of code did the test exercise?

Living research spec · 16 December 2026 · Spike 1 complete · Next spike proposed

[Original question and frozen protocol](SPIKE-01.md) · [Results and counterexamples](RESULTS.md)

## What changed

We asked whether extracting setup, actions and assertions made useful source easier to find. Our version found a relevant implementation in the first three results once in eight attempts. Names plus assertions did it six times. Leave that baseline alone. The 49 tests from mostlylucid.packing at f8e9ffd still fit comfortably in exact search.

All five searches found the right rota test first. All five then showed the developer three constructors for setup. The useful code was further down the same test. In the array example the constructor itself was the interesting operation.

## Next question

Can we follow a value backwards from a check and give the developer the three declarations most worth reading? The developer needs a reason for each lead. A static relationship alone doesn't certify a behaviour.

**Proposed time limit** is one development day. Hold the name-plus-assertion rankings fixed. Keep the existing source order as the control. Trace the expression under the assertion to its producer, preserving constructors when they supply the value. Show the path from the assertion to each proposed symbol. Where the path is ambiguous or leaves supported syntax, say so and keep the old order.

Use the rota and arrays cases for development. Freeze fresh independently labelled examples before claiming an improvement. Include a constructor that really matters, a helper hiding the operation and an unrelated fixture called by most tests. Compare the same three-symbol budget and review lost hits. Reject a new rule that merely removes constructors or invents a relationship. If the improvement only holds on examples used to design the rule, record it as inconclusive.

No model changes, HNSW adoption or source assembly in this experiment. If the ranking problem persists, inspect the labels and source links before adding machinery.
