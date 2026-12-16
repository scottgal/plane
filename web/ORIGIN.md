# Where did the error come from?

The [previous spike](EFFECTS.md) left a hole in our recipe. An oversize response must return False. An interruption must propagate the original exception. Both must leave existing output alone. What if the iterator and the size check both raise OSError("limit")?

We kept the [recipe](publication.recipe.json), eight callers and generated reader grammar. We varied the rejection branch with two exception classes and two messages. For each variant we made the input raise an exception with the same class and message and checked the identity of the propagated object. Neither candidate inspects the message.

## Two ways to retain the distinction

**When we can change the source**, replace the throw at the recognised size guard with the Boolean rejection result the caller expects. The [site variant](state/origin_site.py) changes that one node. Plane re-analyses the result and selects a compatible caller. An invalid chunk still raises. No handler surrounds the iterator.

**When the original source must stay intact**, keep a remaining-byte budget in the [boundary adapter](state/origin_boundary.py). A valid chunk crossing the boundary makes that budget negative. In this particular loop the next operation after the counter update is the throwing comparison, before any write or further read. Only convert an exception to False when the budget has gone negative. Otherwise re-raise it.

The second approach still requires knowledge of the reader. It relies on a precise order of operations, ordinary bytes, a synchronous iterator and a successful private sink. We decline unknown reader shapes. We did not establish this for opaque libraries. The [Z3 check](prove.py) concerns the relationship between the cumulative count and remaining budget. It does not prove Python exception handling.

## Two failed shortcuts

1. The old generated handler converted an unrelated iterator ValueError to a size rejection.
2. Recording the exact exception from the iterator fixed that case. An empty chunk then exposed a second ambiguity. Both the invalid chunk and the size rejection originated in the reader. An adapter that caught every other ValueError still swallowed the wrong error.

These are executable negative controls. Invalid chunks and iterator ValueError are challenges beyond the original recipe's valid input domain. The experiment doesn't broaden all the guarantees of the earlier analyser.

## How much did we actually have to generate?

Each of the four site variants reduces to the same syntax tree as [the earlier assembled reader](state/assembled.py). Plane checked the stored source digest, the recipe and the Python syntax tree, then replayed the earlier source. A changed comparison, a mismatch with the stored digest and a changed recipe each blocked reuse. This is a comparison against one trusted local record. It cannot recognise all equivalent programs or make the evidence portable to a different environment.

Choose the existing assembly for this recipe. The boundary adapter needs more computation and more assumptions. Keep it as an alternative for a future requirement that explicitly forbids editing the reader.

## Reproduction

Run `python3 web/check_origin.py web/state` from the repository root with Python 3.9+, Z3 and assertions enabled. This executes trusted local fixtures and uses a loopback HTTP server. Run `sh web/run.sh ../lucidrag` for the complete experiment from the pinned source archive.

| Check | Result |
|---|---|
| Four reader variants per approach, 18 checks per variant | 72 passed per approach |
| Same exception object propagated before and after partial reads | Passed |
| Invalid chunks, including after exactly 10 MiB | Propagated the validation error |
| Empty, exact-limit and oversized loopback responses | Passed for both representative solutions |
| Earlier assembly | Four syntax matches and 18 additional replay checks |

The counts describe repeated, controlled cases. The four site rewrites generate identical code. Those runs are not independent examples of general synthesis. [Source hashes and observations](state/origin.json) · [Candidate generator](origin.py) · [Checks](check_origin.py)
