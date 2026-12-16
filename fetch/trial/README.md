# Can a recipe change which executable we ship?

Keep the publication rules fixed. Give Khloe two buffer widths within the 8 KiB read ceiling. Require each native client to pass the loopback suite and each managed proof build to pass four IL checks. Then apply the [budget](budget.json).

| Width | Peak observed managed allocation per call | Median staging time | Client bytes |
|---|---:|---:|---:|
| 4 KiB | 4,536 B | 426.3 µs | 5,809,368 |
| 8 KiB | 8,632 B | 590.75 µs | 5,809,368 |

The 6 KiB allocation ceiling selects 4 KiB. Raise it to 12 KiB and both qualify. The preference here is fewer reads on this fixture, so 8 KiB wins with 128 data reads instead of 256, plus one EOF read each. Below 4,536 B neither qualifies. These are illustrative thresholds chosen after a pilot.

The pilot gave medians of 421.9 and 389.4 µs respectively. The order reversed in the [recorded run](observed.json). The allocation difference held. A claim about which is faster needs a better experiment.

## What was measured?

A separate NativeAOT [probe](Probe.cs.txt) compiles the same generated StageAsync method. Each of 30 calls after five warmups stages and hashes 1 MiB between preallocated memory streams. Every call completes synchronously. The allocation limit applies to the largest observed current-thread managed allocation delta. The timing limit applies to the median. Setup and output checks are outside the measurement. This says little about peak process memory, network latency or asynchronous scheduling.

Binary size and loopback behaviour come from the actual clients. IL checks cover arithmetic and publication predicates. A different buffer can change how a stream exposes interruptions. These tests cannot establish equivalence for all streams.

## Replay from Plane's root

```sh
python3 fetch/trial/select_client.py
python3 fetch/trial/check_selection.py
```

Replay compares the requested target with recorded metadata, independently of the machine running Python. Use a copy of budget.json with --request to try another limit. Missing proof results or mismatched inputs can leave the answer unknown. The local reports are trusted experiment records. Hashes check consistency only.

## Build and export on the measured Mac

Use the same prerequisites as fetch/check.sh --native. A new build can produce different binary hashes. Use its own report for export.

```sh
sh fetch/trial/run.sh
python3 fetch/trial/select_client.py --report fetch/bin/trial/osx-arm64/report.json --export fetch/bin/chosen
python3 fetch/check.py fetch/bin/chosen
```

Export requires a new destination and checks the executable digest. The checked-in default stays at 8 KiB. Only macOS Arm64 has run this selection experiment.
