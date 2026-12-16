# Which code produced the asserted value?

16 December 2026. Follow-up to [the original comparison](RESULTS.md).

## Attribution

Run `sh run-spike.sh ../../mostlylucid.packing`, then `python3 attribute.py`. The [fresh requests](fresh.json) came from a separate agent using the README. A second agent reviewed the [answers](fresh_labels.json). Both files were frozen before ranking. These are still exploratory judgements on a familiar repository.

Hold the name-plus-assertion retrieval order fixed. For each test, follow the actual argument of supported xUnit checks through member access, Assert.Single, await and local initialisers to a method or constructor. Promote only declarations already on a direct edge. Keep source order for remaining candidates. [The report](attribution.json) contains both top threes, source lines and reasons. The index records unresolved helpers, unsupported syntax and possible reassignments. A trace identifies a candidate producer. It cannot prove a getter or helper was transparent.

The two development examples work. The rota test now leads with RotaSpace.FindBest and the array test still leads with the PackingProblem constructor. The ten new requests tied at **5/10**.

* Request 7, async ranking. TopKAsync moved from fifth to first by following the asserted result back through the await.
* Request 1, pottery studio. CalendarDefinition moved from second to fifth. The highest-ranked test was about rotas. It happened to set up a relevant calendar. The heuristic promoted the wrong test's actual computations. Removing constructors would also lose this hit.
* Request 5, incomplete search. The correct test came first. The source implementing the policy stayed at rank 30. The call returning the result and the code deciding its value can be quite far apart.

Keep traces as explanations. This did not earn a default ranking change. The exercise lacks a dedicated hidden-helper challenge. Test-local helper calls remain unresolved.

## Does replacing names help?

Run `python3 names.py` after indexing. The original frozen ranking exercise remains untouched. This separate exploratory comparison reuses the two known sets, excludes unsupported requests and uses identical token spacing and source-order expansion. Both arms use the method body alone. Roslyn assigns local variables and parameters slots in declaration order, resolving references by symbol so shadowed identifiers remain distinct. It leaves member names, literal values, types and operators intact. This is search text. Do not compile it or use it to establish equivalence.

| Input | Original eight, symbol hits | Fresh ten, symbol hits | Supporting test hits across both |
|---|---:|---:|---:|
| Original identifiers | 3 | 6 | 13 |
| Local slots | 3 | 7 | 12 |

Only 16 of the 18 requests have a labelled supporting test. A gain of one implementation and loss of one test is weak evidence. Keep meaningful names available for lexical retrieval. Use a separate, typed normal form for the small behaviours we actually understand. [Web fetch](web/README.md) exercises that distinction.
