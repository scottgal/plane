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

## Can the candidates supply the questions?

[Discovery](discover.py) receives the extracted predicates and input bounds. It has no definitions of gap, contact or overlap. For each pair still agreeing on the examples so far, it asks Z3 for valid inputs where their results differ. It minimises the sum of absolute coordinates and sizes, breaking ties in field order. Every supported model answers each question. [Compiled replay](replay.py) must agree before the script prints a report.

Run from research/intervals with the prerequisites above. The first two commands rebuild the reports to stdout. Searches use only the checked-in reports and Python.

```sh
python3 discover.py
python3 discover.py --extend
python3 discover.py 00
python3 discover.py --extend '00?'
python3 discover.py --extend 000
python3 verify_discovery.py
```

Each answer is 1 for collision, 0 for allowed or ? to leave the choice open. [The first two questions](questions.json) put unit cubes at X coordinates (-1, 0) then (0, -1). The other coordinates are zero. [The extended run](extended.json) includes a new edit with one inclusive comparison on Y. It regenerates the first two questions and adds one with Y coordinates (0, -1).

| Candidate | First X | Reversed X | New Y |
|---|---|---|---|
| strict | 0 | 0 | 0 |
| noSeparation | 0 | 0 | 0 |
| inclusive | 1 | 1 | 1 |
| oneSided | 0 | 1 | 0 |
| otherAxis | 0 | 0 | 1 |

The new edit survives 00? but drops out for 000. Matching a finite signature filters candidates. Only the separate unsatisfiable disagreement check establishes equivalence of strict and noSeparation within this model. Unsupported source stays out of retrieval. Solver uncertainty is recorded separately. A new candidate can require another question and the order of candidates can affect the examples, so each answer string belongs to its particular report.

This is a small controlled experiment. All alternatives are edits to one predicate. Pairwise comparison can require quadratic work. The caller still decides which answers are desirable.
