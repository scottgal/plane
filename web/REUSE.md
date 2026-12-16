# Can we stop before generating code?

The [origin spike](ORIGIN.md) recognised an existing solution after making a new one. Reverse that order. What happens if we ask the evidence we already have first?

From Plane's root, run this offline lookup:

```sh
python3 web/retrieve.py web/publication.recipe.json
```

The [catalogue](state/catalogue.json) contains four trusted local Python assemblies. Lookup checks source hashes and compares each required fact. A missing measurement, conflicting result or stale revision rules out a candidate. The result gives the eligible files, reasons for exclusions and one suggestion. We use the fewest source bytes as a deterministic tie-break, then file name. That tells us nothing about performance or maintainability.

The default recipe selects [assembled.py](state/assembled.py). All four satisfy the measured requirements within the declared domain. The earlier handler's known failure becomes relevant if the iterator can raise ValueError. Add ValueError to domain.iteratorErrors and the handler drops out. This is why we retain counterexamples.

The recipe's reader field names the input fixture for the assembly experiment. To require literal retention of a reader, set requireReaderSha256 to the hash of the copy_checked function's source span. This records inclusion in a trusted fixture. Presence of a function alone would not prove arbitrary code called it or establish its licence.

## Change one thing

For the test only, add two temporary neighbours with a stricter boundary and a direct sink. Then change the question or the evidence. The [report](state/retrieval.json) shows why every candidate passed or failed.

| Change | Observation |
|---|---|
| Original request | Reuse assembled.py |
| Reduce the limit by one byte | Select the stricter variant |
| Require 16 KiB chunks | No match |
| Require a visible prefix on both failures | Select the direct variant |
| Pin the throwing reader's source | Select origin_boundary.py |
| Allow the iterator to raise ValueError | Exclude bridged.py |
| Modify the pinned assembly after indexing | No match, source drift |
| Remove the selected solution's rejection signal measurement | Fall back to origin_site.py |

Run `python3 web/check_retrieval.py web/state` to rebuild the evidence and reproduce the tests. This step executes trusted local fixtures. Lookup itself never executes the candidate files. Neither step needs embeddings, a model or a remote service.

The experiment starts with a known family of solutions. The indexer extracts the numeric bounds from the reader syntax and runs probes at the limit, one byte over it and on failures after a prefix. Exact chunk size matching is conservative. Results are scoped observations, not proofs. The catalogue is small enough to inspect by hand. We trust its contents. [The next experiment](REFRESH.md) tracks which measurements depend on the checker, runtime and probe inputs. If your Python build differs, run `python3 web/check_retrieval.py web/state --refresh` before lookup.
