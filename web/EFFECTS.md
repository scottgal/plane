# When can we generate the glue?

[Distinguishing identical exceptions and reusing an earlier solution](ORIGIN.md)

A caller can keep every byte private on failure and still do the wrong thing. The [recipe](publication.recipe.json) requires a normal True result on success, False on a size rejection, and an OSError on an interrupted read. Both failures must leave the output untouched.

The earlier [publication experiment](PUBLICATION.md) told the analyser how the reader would exit. This time [Plane reads the generated Python loop](reader_effects.py). It checks the initial counter, positive chunk bounds, cumulative update, rejection before the write and the final return. It extracts how success and oversize are signalled. The iterator supplies the interruption behaviour as an explicit assumption. A rejected input must have at least one prior write because the first allowed chunk cannot exceed the total limit. Empty input and interruption before the first chunk have no writes.

This is a restricted syntax recogniser. An unfamiliar helper, changed write order or unrecognised counter update gives an unknown result. Plane keeps its original [eight callers](callers.py) fixed and varies just the rejection statement in the reader derived from LucidRAG.

## Does the distinction survive composition?

| How the reader rejects oversize | Output policy matches | Also matches the required signals | Additional matches with a generated handler |
|---|---|---|---|
| Return False | 2, 6 | 2, 6 | None needed |
| Raise ValueError | 2, 3, 6 | None | 2, 3, 6 |
| Raise OSError | 2, 3, 6 | None | None |

Caller 3 publishes its temporary buffer after any normal return. A False return therefore exposes the first 10 MiB. An exception skips that statement. All three throwing-reader candidates still need to translate the oversize exception into False.

The [bridge search](bridge.py) tries one typed exception handler around each caller. With distinct exception types, catching ValueError preserves the interruption signal. When both events raise OSError, a handler based solely on exception type cannot distinguish them. Plane declines that composition. It does not parse message text. This is a limit of this search space.

## A counterexample to the generated solution

The [assembled example](state/bridged.py) works under the declared input contract. Positive chunks contain at most 8,192 bytes. The iterator can fail with OSError and writing to the private and public buffers is assumed to succeed. The reader's separate invalid-chunk ValueError is outside this domain.

Now let the iterator yield three bytes and raise ValueError for malformed input. The generated handler catches it and returns False, incorrectly reporting a size rejection. We recorded that execution as a counterexample. The current compatibility check only supports the narrow environment and abstains when the iterator can also raise ValueError. This is a manually specified restriction, not automatic discovery of every exception a source can raise.

## Evidence

Three readers × eight callers × five events produced 120 comparisons. The events were nonempty success, oversize, interruption after a prefix, empty input and interruption before any input. The analyser predicted both the final output visibility and the caller's return or exception type before execution. All 105 resolved pairs matched. Dynamic dispatch in caller 8 left 15 unknown. The three generated adaptations passed 15 additional checks. The shortest matching adaptation also passed the three loopback HTTP cases.

These are controlled fixtures written for this grammar. They exercise the distinction, without estimating accuracy on unseen projects. [Evidence and counterexample](state/effects.json).

From the repository root run `python3 web/check_effects.py web/state` with Python 3.9+ and assertions enabled. This uses the tracked reader and local loopback only. Run `sh web/run.sh ../lucidrag` for the complete pinned experiment. Both commands execute trusted local code.
