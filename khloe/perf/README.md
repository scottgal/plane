# Would a smaller buffer earn its keep?

The [reader replay](../STREAM.md) showed that buffer width can change behaviour. What would we gain by accepting the narrower reader where its assumptions hold?

[BenchmarkDotNet](Bench.cs.txt) measures the reviewed source method and two projections at a 10 MiB limit. Each invocation wraps an existing payload in ByteArrayContent, creates a destination, reads and publishes or rejects. The payload is created outside measurement. There is no network traffic. The source control catches a size exception on the known oversized input only. The two projections return a Boolean.

## Two short runs

Apple M5, Arm64, .NET 10.0.5, Release. Each cell shows the two medians of three iteration means. Allocation is managed bytes per operation. Full measurements and the target environment are in [observations.json](observations.json).

| Payload | Source | Wide (16 KiB) | Narrow (8 KiB) |
|---|---:|---:|---:|
| 4 KiB | 881 / 859 ns | 862 / 863 ns | 720 / 733 ns |
| 1 MiB | 222 / 216 µs | 210 / 231 µs | 225 / 237 µs |
| 10 MiB + 1, rejected | 2.48 / 2.45 ms | 2.32 / 2.54 ms | 2.31 / 2.46 ms |

For 4 KiB, the narrow reader allocated 21,016 bytes in both runs. The others allocated 29,208. For 1 MiB all three allocated roughly 4 MiB. Rejecting the oversized input still allocated about 32 MiB. Private staging can be expensive even when zero bytes reach the caller.

The [illustrative budget](budget.json) allows 24 KiB allocated per operation and a 2 µs median for the 4 KiB fixture. Only Narrow cleared both thresholds in both runs. The thresholds were chosen after measurement to exercise selection. These short runs cannot establish a general speed ranking, tail latency, peak memory or a production service level.

## Replay

From Plane's root, inspect the existing measurements without executing candidates.

```sh
python3 khloe/perf/evidence.py
python3 khloe/perf/check_perf.py
```

The check uses the environment requested in the budget file. It does not detect your current hardware. It requires two distinct reports for the same environment, workload, size, harness, recipe and reviewed sources. The worse run for each metric decides the result. Missing evidence gives unknown. This is a separate performance filter. Correctness and environmental assumptions still govern eligibility.

To measure again, run `sh khloe/perf/run.sh` twice, separately on an idle machine. Each run prints a directory containing local raw results. Supply those two directories to `python3 khloe/perf/evidence.py --collect DIR1 DIR2 > /tmp/plane-runs.json`. Query with `--reports /tmp/plane-runs.json` and `--request` pointing to a budget for the measured environment. This uses the same pinned LucidView object as the stream replay. It also requires the BenchmarkDotNet NuGet package.
