# Can we recover the same index from C#?

The [first run](index.py) used four hand-written interval calculations. The [second](boxes.py) starts with [BoxGeometry.Overlaps](https://github.com/scottgal/mostlylucid.packing/blob/f8e9ffd69bdd9392012ee71bb5e40112ba2f9544/src/Mostlylucid.Packing/Spatial/BoxGeometry.cs#L33). Only strict comes from that project. The other four are controlled edits made in memory. The packing checkout stays untouched.

## Reproduce

Use Python 3, Z3 on PATH, .NET 10 and a sibling checkout of mostlylucid.packing with BoxGeometry.cs from the revision above. Start at the Plane repository root.

```sh
cd research
dotnet build -c Release
cd intervals
python3 boxes.py
python3 -m unittest
python3 verify_boxes.py
```

[Roslyn extraction](../BoxPredicate.cs) pins the file digest to keep the types, validation and bindings fixed. It translates the return expression recursively. It accepts a small set of Boolean operators, comparisons, position fields and widened sums. An unsupported expression gets no model. The Python harness supplies the alternative expressions to the same translator via box-variant.

I supplied the cases. For two valid axis-aligned boxes with integer coordinates, a gap on any axis separates them. Positive shared length on every axis gives positive volume. The remaining case is contact at a face, edge or corner. The harness reuses the bounds and independent shared-length definition from [the earlier model](../overlap.smt2). It makes two Z3 queries per case per supported expression. No solver is needed to filter [the saved rows](boxes.json).

| Predicate | Gap | Touch | Volume shared |
|---|---|---|---|
| Original | false | false | true |
| Negated separation | false | false | true |
| Inclusive | false | true | true |
| One inclusive comparison | false | both | true |
| First addition narrowed | unknown | unknown | unknown |

[The replay](verify_boxes.py) builds the original and four variants in a temporary project. It checks 125 offsets of unit cubes and a separate placement with both X coordinates at Int32.MaxValue. Removing the first widening cast makes the identical cubes appear disjoint in that last case. The extractor abstained before execution. The replay explains why that was useful.

The result covers the predicate for valid inputs. We still supply the source location, field meanings, input bounds and geometric questions. The experiment does not infer the contract of an arbitrary method.
