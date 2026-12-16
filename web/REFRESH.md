# How much of the evidence survives a change?

A reader can preserve the original exception after three bytes and swallow it after one full chunk. We made a temporary reader that does exactly that. The old three-byte test made it look suitable for a recipe requiring ValueError propagation.

We kept the source and recipe fixed and added an 8,192-byte prefix to that test.

| When we asked | Lookup for the wider recipe |
|---|---|
| Three-byte observation only | Eligible |
| Extra case required, old result on file | Abstain, evidence stale |
| After measuring both prefixes | Reject, exception identity differs |

The original recipe only requires OSError. Changing the ValueError probe leaves that lookup available. The catalogue now includes both ValueError prefixes. If observations disagree, the affected fact is recorded as mixed. We still don't know what happens at every possible prefix.

## Reproduce it

From Plane's root, use only the trusted fixtures. Refresh can execute them. Lookup reads source and evidence without executing candidates.

```sh
python3 web/check_retrieval.py web/state --refresh
python3 web/retrieve.py web/publication.recipe.json
python3 web/check_refresh.py web/state
```

Each of four readers has five groups of facts. Each group gets a hash of the source and its declared measurement inputs. [The experiment](check_refresh.py) checks which probes actually ran and compares every refreshed record with a fresh measurement of all five groups.

| Changed input | Groups repeated per affected reader |
|---|---|
| Nothing | 0 |
| Missing rejection signal | 1, rejection |
| Add a third ValueError prefix of 8,193 bytes | 1, ValueError |
| Use a list as the output sink | 4, all execution checks |
| Change the checker revision marker | 4, all execution checks |
| Change the Python version marker, edit reader source or encounter an unknown group | 5, including static analysis |

All 12 comparisons matched a clean rerun. [See the recorded results](state/refresh.json). A list sink cannot satisfy the bytearray recipe even when observed outputs agree. An unknown dependency stops lookup until we decide how it affects the measurements.

We simulated changes to the checker and runtime identifiers. The sink, source and fault injections really changed. The dependency list is hand-written for these self-contained fixtures. Python's version string cannot identify every environment difference. A different Python build can require a local refresh. We trust the local records and the tools that produce them. These hashes neither authenticate results nor discover undeclared dependencies.
