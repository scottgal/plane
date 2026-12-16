# Can we choose better probes before seeing the faults?

Freeze [the plan](probes.json) before writing the variants. The budget is five calls per candidate per arm. Compare the current catalogue probes against three alternatives. Change the sizes and fault positions alone, change the zero bytes to a repeating 0 through 250 pattern alone, then combine both changes with a one-byte first chunk followed by full chunks and any remainder.

Use the same oracle throughout. Require exact output on success, empty output on failure, Boolean success or rejection and the original exception on interrupted input. Count distinct faulty readers detected and keep the first counterexample. Check all arms on the unmodified assembly. Record bytes offered as well as calls. Equal calls needn't mean equal cost.

The test extractor recognises the local challenge loop in check_origin.py. It takes the empty and largest accepted sizes, the explicit rejection and the last two accepted sizes for fault injection. The source supplies the chunk bound. The previously extracted C# guard must agree with the reader. Pattern and chunk layout are experiment choices. LucidRAG's WebFetcher tests don't directly specify these reader cases.

## What happened

| Five calls per variant | Detected out of 22 | Bytes offered across variants |
|---|---:|---:|
| Original | 17 | 461,553,816 |
| Changed sizes and faults | 17 | 922,746,878 |
| Changed payload alone | 20 | 461,553,816 |
| Combined | 20 | 880,803,844 |

The changed sizes caught empty-input rejection and publication after a full chunk on OSError. They missed two swallowed early errors. The patterned payload exposed zero filling, chunk reversal and stream reversal. Every variant failed somewhere, but no single arm caught them all. [First counterexamples](state/probe_results.json) include the input length and fault. Counts exclude the passing control.

We adopted the pattern and retained the original positions in the catalogue. This still misses two faults. The variants are hand-written by the experiment author after freezing the plan in 9d562dd. They are related examples, not a blind sample of real defects. Reproduce with `python3 web/check_probes.py web/state`.
