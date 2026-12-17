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

## Can we extend the index without asking everything again?

Run from research/intervals after the Release build. The first command adds the Y edit to the saved four-candidate index and carries forward the caller's two decisions. The second searches the extended fixture after the caller answers the new question.

```sh
python3 discover.py --incremental 00
python3 discover.py --extend 000
python3 verify_incremental.py
```

The first returns `00? strict noSeparation otherAxis`. The caller has only answered the two X examples. The second returns `strict noSeparation`. The question mark is important. A new observation needs an answer from the recipe or caller.

For each saved question we evaluate only the added predicate. We group candidates by the resulting answers, skip previous equivalence results and check remaining pairs within each group. A new example goes to every supported predicate. We transfer caller choices by all twelve named input values, so moving a question or reordering JSON fields preserves the answer. A missing previous question raises an error.

[Measured on this fixture](verify_incremental.py), both paths produced identical extended reports.

| Work | Full rebuild | Add Y edit |
|---|---:|---:|
| Pair comparisons sent to Z3 | 4 | 1 |
| Candidate answers computed by Z3 | 15 | 7 |
| Z3 processes | 10 | 5 |
| check-sat commands | 25 | 12 |

Repeating the update with the same candidates used zero solver calls. Source extraction and compiled replay still run for the whole fixture. These are work counts for one tiny example, with no claim about elapsed time or larger corpora.

This assumes a trusted local report. We check the original file digest and fingerprints of the extracted predicates and input bounds. A changed base file still requires rebuilding. Controlled edits to the extracted models can be refreshed individually. Replaying all answers catches a stale Boolean. This does not independently re-prove the saved equivalence records.

## What survives a change to an existing predicate?

From research/intervals, run the update, choose an answer for the new question, then compare with clean builds.

```sh
python3 discover.py --revise 000
python3 discover.py --revised 0000
python3 verify_revision.py
```

The controlled revision changes one Z comparison in noSeparation. All three existing answers survive, even though the equivalence with strict has ceased to hold. Each predicate fingerprint includes its input bounds. We invalidate the changed predicate's answers and every equivalence involving it. The four untouched predicates keep twelve answers. We recompute three for the edit. It still looks just like strict, so we ask the solver again.

Z3 puts one unit cube at the origin and another at Z = -1. The [compiled results](revised.json) differ. The original caller's 000 becomes 000? and still admits both candidates. Answering 0000 leaves strict alone. Reverting the edit requires a fresh proof.

| Work | Clean build | Selective update |
|---|---:|---:|
| Pair comparisons | 3 | 1 |
| Candidate answers computed | 15 | 8 |
| Z3 check-sat commands | 24 | 14 |
| Questions retained | 3 | 4 |

A fresh build distinguished the candidates without the first X example. That example still matters to the caller. Transferring answers to a report missing a requested input fails explicitly. Passing the earlier inputs to discover via the required argument retains them even with no saved proofs. The clean build with those inputs agrees with the update on all 81 combinations of 0, 1 and ?.

The pair attached to a question records how it was discovered. It may stop distinguishing that pair after an edit. Compiled replay still covers all retained examples. This experiment changes a known variant while keeping the reviewed source file and its type definitions pinned.

## What does a real test require of the predicate?

[TwoCubesCanTouchButCannotOccupyTheSamePosition](https://github.com/scottgal/mostlylucid.packing/blob/f8e9ffd69bdd9392012ee71bb5e40112ba2f9544/tests/Mostlylucid.Packing.Tests/BoxPackingTests.cs#L12) puts two cubes of side two in a container four units long. Each can start at X = 0 or X = 2. The test expects two conflicts, an optimal selection of two boxes and a verified layout.

Run the first two searches from research/intervals with Python alone. Regeneration requires the pinned packing commit in the sibling Git checkout, the Release build of Plane, .NET 10, Z3 and the packing project's test dependencies including OR-Tools.

```sh
python3 test_recipe.py
python3 test_recipe.py --distinct-origins
python3 verify_recipe.py
```

[The harness](test_recipe.py) exports a temporary copy of the pinned commit. It selects the test and the end of its first assertion by hand. The [probe](TestProbe.cs.txt) runs the setup and assertion, recording the inputs to [the collision decision](TestGeometry.cs.txt). It then substitutes all 16 possible sequences of four Boolean answers. It checks that the inputs and order stay fixed. The count assertion accepts six sequences.

| X of A | X of B | Original | Inverted |
|---:|---:|---:|---:|
| 0 | 0 | 1 | 0 |
| 0 | 2 | 0 | 1 |
| 2 | 0 | 0 | 1 |
| 2 | 2 | 1 | 0 |

The original trace is 1001. Each of the four calls can be true or false in some passing sequence. Keeping four independent answers would lose the constraint. The [saved recipe](recipe.json) retains the six combinations, joins the index by concrete input and checks the combined answer in test order.

The test inputs use side two. We add them as required observations to the earlier unit-cube index. An inverted control gets a separate solver prediction. Every indexed prediction must agree with the compiled calls. The original count admits strict, noSeparation, otherAxis and inverted. The narrowing edit passed the test but remains unindexed because the translator cannot model its addition.

The probe also runs the entire test for each implementation. **Inverting the collision predicate still passes.** The packer selects both cubes at the same position. The final layout check calls the same inverted rule. We observed this by recording both input coordinates during that check.

The optional distinct-origins filter adds our own requirement using those coordinates. It drops inverted. It cannot establish general non-overlap or distinguish the Y-axis edit. The six sequences describe only the first assertion. We ran the complete test on the seven concrete candidates, not all possible implementations.

## Which question would narrow the search?

Run from research/intervals. The first four commands use only Python and the saved evidence.

```sh
python3 followup.py
python3 followup.py --answer allow
python3 followup.py --answer collision
python3 followup.py --answer allow --fact
python3 verify_followup.py
```

[The selector](followup.py) starts with the conflict-count assertion and the additional requirement that the selected origins differ. It checks the source revision and candidate fingerprints before consulting the earlier [disagreement examples](extended.json). For each example it counts how many unresolved candidate pairs would give different answers. It picks the highest count, breaking ties by the twelve input values. If no example helps and equivalence is unproved, the result stays unresolved.

The packing test moves two cubes along X. The next useful example puts a unit cube at (0, 0, 0) and another at (0, -1, 0). They touch along Y. The original trace gives no answer to this question.

| Explicit caller answer | Candidates left | What we know |
|---|---|---|
| Allow this placement | strict, noSeparation | A separate proof establishes their equivalence within the extracted model. |
| Count this placement as a collision | otherAxis | Only this candidate fits the observations. It could still violate a general rule about contact. |

The caller supplies the answer. The optional --fact flag prints an xUnit method for the test class, without changing the packing checkout. [The replay](verify_followup.py) compiles both alternative methods in a temporary copy, runs each against all three candidates and checks the exact pattern of passes and assertion failures. The two expectations are alternatives. Only the chosen one belongs in a regression suite.

## Does the last candidate actually meet the contract?

The earlier question concerned one placement. Now supply a rule over **all** valid pairs of axis-aligned boxes. These are three explicit alternatives. The example alone cannot tell us which rule the caller wants.

Run from research/intervals. Lookups read the saved report with Python alone. Building the report and running the tests require the same dependencies as the three-axis extraction spike.

```sh
python3 acceptance.py volume
python3 acceptance.py contact
python3 acceptance.py y-face --explain
python3 acceptance.py build
python3 verify_acceptance.py
```

[The checker](acceptance.py) calculates the shared length along each axis from the earlier end and the later start. It asks Z3 for a disagreement between each rule and each of the three remaining predicates over positive Int32 sizes and signed Int32 positions. A separate Python calculation evaluates the rule on each witness. The compiled C# must return the opposite value before we record a refutation.

| Rule | Required answers on the original test | Result |
|---|---|---|
| Positive volume in common | 1001 | strict and noSeparation satisfy the model |
| Any contact, including edges and corners | 1111 | Conflicts with the count assertion, which accepts exactly two conflicts |
| Positive overlap on X and Z, with either contact or overlap on Y | 1001 | Compatible with the assertion. All three remaining models fail |

[The saved report](acceptance.json) includes seven replayed counterexamples. In particular, otherAxis answers the earlier Y question correctly under the third rule. Swapping the arguments immediately breaks it. A control outside the catalogue makes both Y comparisons inclusive. Its extracted predicate satisfies the third rule. This control checks that the rule is achievable. It has not passed through the full application recipe.

A noMatch result applies only to the supported shortlist that passed the existing test and distinct-origins check. A conflict calls for revisiting the requirements. If no candidate qualifies and a solver check is unknown, the result is unresolved. These conclusions apply to the extracted mathematical predicates with the pinned source and input bounds. They say nothing about arbitrary code, invalid inputs or the rest of the packing application.

## Can Khloe fill that gap once?

From research/intervals the checked-in [generated catalogue](generated) can be queried offline with Python.

```sh
python3 resolve.py volume
python3 resolve.py contact
python3 resolve.py y-face
```

The first query finds the existing implementations. The second reports conflicting requirements. The third retrieves the saved C# expression. To start with an empty catalogue, install the packing test prerequisites described above and run the following.

```sh
dotnet build ../khloe -c Release
dotnet build ../Plane.csproj -c Release
catalogue=$(mktemp -d)
python3 resolve.py y-face --catalogue "$catalogue"
python3 resolve.py y-face --catalogue "$catalogue"
python3 -m unittest verify_resolve
```

[The resolver](resolve.py) invokes [Khloe](../khloe/BoxEdits.cs) only for a demonstrated gap. This is a deterministic generator. Roslyn locates the comparison tokens in each of the three shortlisted predicates. Each proposal flips exactly one strict or inclusive comparison, leaving the wider arithmetic intact. The harness independently restricts the text to that edit set before compilation.

Plane translated each proposal back to a model. The first fifteen disagreed with the required rule. The sixteenth changed the other Y comparison in otherAxis. Z3 found no disagreement for valid inputs. In a temporary checkout of the pinned packing revision the harness replaced the original predicate and ran all 49 tests. It extended the existing packing test with a distinct-position check and 125 unit cube placements calculated from the shared lengths. All passed.

The entry contains the source expression, parent, packing revision, model and contract fingerprints, test count and proposal outcomes. The expression depends on the original types, validation and method context. [Packing licence](generated/packing.LICENSE). Reuse is exact, keyed by revision, recipe evidence and contract. The cache assumes a trusted local directory. Its digest detects accidental changes. It does not certify the issuer or establish that a new runtime satisfies earlier assumptions. The tests check that a failed application run cannot register an entry and that reuse launches no external process.

## Can a salon reuse the packing result?

[The second client](salon.py) asks whether two appointments overlap for the same technician. It uses a single day, whole minutes and half-open intervals. A booking may finish at 1440. The recipe has a different digest from the one that produced the stored C# expression.

From research/intervals, with Python 3, Z3, .NET 10 and the pinned sibling packing checkout described above, run the following. The emitted project can then run independently with .NET 10.

```sh
dotnet build ../Plane.csproj -c Release
folder=$(mktemp -d)
python3 salon.py --emit "$folder/salon"
printf '0,600,60,0,630,30\n0,600,60,1,600,60\n0,600,60,0,660,60\n' | dotnet run --project "$folder/salon" -c Release
python3 salon.py --stride 2 --maximum 2147483647
python3 -m unittest verify_salon
```

Supply two triples of technician number, start minute and duration per line. The three examples return clash, free and free. The console reads one pair at a time. It does not book appointments.

The [adapter](salon/Calendar.cs.txt) maps time to X, technician number times a spacing to Y, and fixes Z at zero. Depth and height are one. The retrieved predicate counts Y contact as a collision. That makes a difference.

| Mapping | Outcome |
|---|---|
| Y = technician | Two one-minute bookings starting at zero for technicians 0 and 1 falsely clash. |
| Y = 2 × technician, IDs 0 through 1023 | The projection fits and the stored rule agrees with the appointment rule throughout the model. |
| Y = 2 × technician, all non-negative Int32 IDs | At ID 1,073,741,824 the checked multiplication overflows. |

The search tries spacings one and two. Both counterexamples came from Z3 and replayed in the emitted C#. See [the successful search](salon/observed.json) and [the wider domain](salon/overflow.json). A failed search is limited to the attempted mappings.

The earlier result establishes that the extracted expression implements the packing contract under its bounds. We check its digest, pinned revision, proof status and recovered model. We then ask Z3 whether the projected values can escape those bounds and whether the packing **contract** can disagree with the appointment rule. We never ask Khloe to produce another predicate. The previous application tests do not establish that this caller works.

The harness compiles the new application with the original three records and licence. It compares 11,664 ordered pairs of appointments over eight minutes and three technicians, plus six boundary and invalid cases, with a separate minute-range calculation. Emission requires both the symbolic checks and the compiled comparisons. The client hash covers the source files, project and licence.

The projection and its mathematical model were supplied by hand. The compiled tests help detect discrepancies between them. This is a trusted local corpus, with no independent certificate checker. A direct appointment comparison would be simpler in production. This experiment asks whether evidence can transfer across recipes.

## Can Plane derive the appointment mapping?

[The adapter search](derive.py) keeps the same salon and packing contracts. Instead of naming the axes, give it three roles. One represents an interval in minutes, one represents the technician as a unit interval at a scaled ID, and one stays at zero with unit length. It may permute those roles and choose any positive Int32 spacing whose product with the largest ID fits in Int32.

Run from research/intervals with the prerequisites above.

```sh
folder=$(mktemp -d)
python3 derive.py --emit "$folder/app"
printf '2147483647,0,1,2147483647,0,1\n2147483647,0,1,2147483646,0,1\n' | dotnet run --project "$folder/app" -c Release
python3 -m unittest verify_derive verify_salon
```

The client returns clash then free. [The recorded search](salon/derived.json) starts with no examples. Z3 chooses the smallest spacing, breaking ties by permutation order. With the mapping fixed, Plane asks for any valid pair of appointments violating the caller's requirements. A counterexample becomes a new constraint on the choice of mapping. This alternation keeps the arithmetic linear. The ID or the spacing is always known when multiplying them.

The first proposal puts technician numbers on Y. The first two technicians collide at the same minute. The next mapping keeps Y constant, puts time on X and technician IDs on Z. Unit intervals on Z can touch without colliding. This works across the full non-negative Int32 ID range, including the case where the original adapter overflowed. Plane compiles the chosen projection with the same retrieved predicate and checks 11,670 cases before emission.

With the original axes fixed and IDs through 1023, the solver recovers spacing two. With contact counting on every axis, it finds no mapping in this family because back-to-back appointments would collide. Exhausting the iteration budget or getting an unknown answer leaves the search unresolved.

The transformation family and both contracts are still supplied. The search cannot invent a new representation. The symbolic check covers the model. Compiled examples separately exercise the emitted adapter.

## Can the packing machinery disappear?

[Specialisation](specialise.py) starts with the recorded derived salon client. It recovers the packing expression from the catalogue, repeats the adapter checks and confirms the client hash. It then searches for a scalar expression that agrees with the projected packing predicate on valid appointments. Each counterexample rules out other candidates giving the same wrong answer.

The search tries conjunctions of up to three comparisons drawn from nine choices, including technician equality and comparisons of start times with the other start or end. Four counterexamples and five solver checks were sufficient. The shortest matching conjunction in that grammar was

```csharp
techA == techB && startA < startB + durationB && startB < startA + durationA
```

Validation still runs before the decision. Valid times sum to at most 1440. The emitted client retains the original licence and drops all three packing record types. The search space and translations are hand-written. This experiment makes no claim of global minimality.

From research/intervals with the prerequisites for the derived salon client, install the pinned verifier locally and emit to a new directory.

```sh
folder=$(mktemp -d)
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$folder/tools"
export PATH="$folder/tools:$PATH"
python3 specialise.py --emit "$folder/app"
printf '0,600,60,0,660,30\n0,600,60,0,659,30\n' | dotnet run --project "$folder/app" -c Release
python3 -m unittest verify_specialise verify_derive verify_salon
```

The two answers are free and clash. [The compiled proof](salon/Proof.cs.txt) independently compares the later start and earlier end under the appointment bounds. DotNetProve checks the scalar helper compiled into the measurement harness. The [tests](verify_specialise.py) change one strict comparison to inclusive and require a refutation confirmed by compiled replay. The validation, console path and general compilation process remain outside that proof. Both client versions were also compared on 11,672 cases, including invalid inputs and the maximum technician ID.

[Observed on .NET 10.0.5](salon/specialised.json), the [measurement loop](salon/Measure.cs.txt) ran 128,000 valid calls per implementation after warming each up. Each returned 32,000 clashes. Thread allocation was 24,576,000 bytes for the original (192 per call) and zero for the specialised decision path. The measurement excludes console parsing, setup and exceptions. It establishes neither latency nor allocation behaviour on other runtimes.

## Can a different schedule retrieve the scalar directly?

[The room reservation client](rooms.py) compares two bookings for a room using timestamps with explicit UTC offsets. The [adapter](rooms/Rooms.cs.txt) subtracts a common origin, rejects timestamps off the grid, then divides elapsed ticks by the slot length. It supplies the room number as the resource and the positive difference of the endpoint indices as the duration. An interval ending exactly when another starts is allowed.

The salon proof was over **integers**. Its largest permitted end was 1,440. Dividing both elapsed times by the same positive slot size preserves order and equality for grid-aligned instants. The caller must establish that every endpoint fits. At 15 minutes per slot a seven-day window needs 672 slots. At five minutes it needs 2,016. The interval from slot 1,440 to 1,441 is already outside the saved bounds. The resolver withholds source in that case. This says nothing about whether a different mapping could work.

From research/intervals with Python 3, query the [local scalar entry](rooms/scalar.json). No compiler, solver or model is needed for either lookup.

```sh
python3 rooms.py
python3 rooms.py --minutes 5
```

To exercise the second caller, use .NET 10 and a sibling mostlylucid.packing checkout containing revision f8e9ffd. The script takes [Period.Overlaps](https://github.com/scottgal/mostlylucid.packing/blob/f8e9ffd69bdd9392012ee71bb5e40112ba2f9544/src/Mostlylucid.Packing/Calendar/Definitions.cs#L22) from that revision for the comparison harness only. Emission needs a new directory.

```sh
folder=$(mktemp -d)
python3 rooms.py --emit "$folder/app"
printf '7,2026-12-14T10:00:00+00:00,2026-12-14T11:00:00+00:00,7,2026-12-14T12:30:00+02:00,2026-12-14T13:00:00+02:00\n' | dotnet run --project "$folder/app" -c Release -- 2026-12-14T00:00:00+00:00
python3 -m unittest verify_rooms
```

Both bookings use room 7. The second starts at 10:30 UTC, so the answer is clash. The window is seven elapsed 24-hour days. Local time-zone rules and calendar-day transitions are outside this experiment.

The [recorded run](rooms/observed.json) agreed on 213,444 ordered booking pairs using two rooms and selected boundaries around midnight. It also rejected six invalid reservations. The emitted application contains the exact saved Calendar.cs, the new caller, its console and the original licence. The packing project is absent. The prior IL evidence covers the scalar only. The timestamp conversion has comparison tests and a supplied mapping, with no IL proof.

This remains a single-entry trusted catalogue. We check the saved client digest, legacy proof outcome, proof specification and parent record. To independently regenerate the entry with the specialisation prerequisites and dotnet-prove on PATH, run `python3 rooms.py --rebuild`. Measurements can vary across runtimes.

## Can five-minute bookings reuse the same source?

Moving the origin to the earlier start still leaves a week-long booking 2,016 slots long. The scalar's proof stops at 1,440. But to decide whether two bookings clash, we only need to know which endpoints come first and which coincide.

For each endpoint, count how many of the four endpoints fall strictly before it. The last two slots of the week, [2014, 2015) and [2015, 2016), become [0, 1) and [1, 3). The shared endpoint gets the same number twice. One booking can finish as the next starts.

```sh
python3 rooms.py --minutes 5
python3 rooms.py --minutes 5 --adapt
python3 rooms.py --prove-rank
python3 -m unittest verify_rank
```

The first lookup still reports `outsideEvidence`. The second checks the saved [proof record](rooms/rank-proof.json) and reuses Calendar.cs unchanged. The last two commands require dotnet-prove on PATH.

DotNetProve checked the [handwritten adapter](rooms/Rank.cs.txt) and scalar together for positive-length intervals with signed 32-bit endpoints and non-negative room IDs. Changing one comparison to count ties still passes the bounds check. The decision check finds a counterexample and replays it.

Timestamp conversion remains outside the proof. The [compiled comparison](rooms/ranked.json) matched Period.Overlaps on 213,444 pairs. Ranks belong to one pair and discard elapsed time. Never use them to calculate a bill or enforce a minimum gap.

## Does ranking keep enough information for room turnaround?

Suppose the room needs ten minutes of cleaning between bookings. On the five-minute grid, the [compiled counterexample](rooms/turnaround.json) gives two schedules for the same room.

| First booking | Second booking | Ranks | Time to clean | Decision |
| --- | --- | --- | --- | --- |
| 09:00 to 09:05 | 09:20 to 09:30 | 0, 1, 2, 3 | 15 minutes | Free |
| 09:00 to 09:05 | 09:10 to 09:15 | 0, 1, 2, 3 | 5 minutes | Clash |

No function of those four ranks alone can return both answers. To find this example, [RanksSuffice](rooms/TurnaroundProof.cs.txt) runs the mapping on two independent pairs, assumes the outputs coincide and asks whether the requested decisions must agree. DotNetProve finds inputs that violate the claim and replays them against the compiled code.

| Minimum gap | Do ranks retain enough information? | Does the original overlap decision work? |
| --- | --- | --- |
| None | Yes | Yes |
| Five minutes | Yes, a tie identifies an immediate handover | No |
| Ten minutes | No | No |

For a positive gap, the supplied repair extends both end times by the required slots **before** ranking. The extension only affects the comparison. Cleaning can finish after the scheduling window. The compiled proof compares the repaired decision with the gap measured directly on the original slots, including reversed booking order and different rooms.

Run the experiment from this directory with dotnet-prove on PATH.

```sh
folder=$(mktemp -d)
python3 turnaround.py --slots 2 --emit "$folder/app"
python3 -m unittest verify_turnaround
```

Each invocation checks its chosen gap for one seven-day window of 2,016 slots. The emitted client uses the same input format as rooms.py. The timestamp layer has 4,050 test comparisons at ten minutes. The proof starts at validated integer endpoints.

## Can Plane derive the turnaround adapter?

Run this from the intervals directory with Z3 and dotnet-prove on PATH.

```sh
folder=$(mktemp -d)
python3 turnaround.py --derive --slots 2 --emit "$folder/app"
cat "$folder/app/Turnaround.cs"
python3 -m unittest verify_shifts verify_turnaround
```

The [search](shifts.py) can move each start earlier and each end later by independently chosen whole slots. The fitting step sees only labelled booking pairs. It minimises total movement, preferring to leave starts alone on a tie. A separate query uses the requested gap to find the most widely separated pair the candidate still gets wrong.

For ten minutes, the [recorded search](rooms/shifts.json) took two corrections.

| Candidate | Counterexample in five-minute slots | Why it failed |
| --- | --- | --- |
| Keep all endpoints | [0,1) then [2,3) | One free slot leaves too little time to clean |
| Extend only the first argument by two | [2,3) then [0,1) | The earlier booking came second in the call |

The next candidate passed. The generated call was `Rank.Clash(a, s, e + 2, b, t, u + 2)`. DotNetProve independently checks the compiled composition against the original gap rule before emission. A test deliberately drops one extension from the generated source and verifies that emission fails.

The search depends on the window. For a requested gap of 2,016 slots it found shifts of 2,015. Two positive-length bookings in this week can leave at most 2,014 slots between them. Either threshold rejects every same-room pair. A longer window would need a fresh check.

## How far can we widen the scheduling window?

Suppose a room needs a full week between uses. The first booking ends on Monday at 00:05. Can the next booking start the following Monday at 00:00? It starts five minutes too soon.

The seven-day client never faced that question. Its window closed at midnight, so the second booking couldn't fit. Allow just one more five-minute slot and the old adapter says free.

| Same room, five-minute grid | Window | Result |
| --- | --- | --- |
| Original adapter | 2,016 slots | Proved for all valid pairs |
| Same adapter with a wider caller | 2,017 slots | Refuted for [0,1) and [2016,2017) |
| Newly derived adapter | 2,017 slots | Proved with both ends extended by 2,016 slots |

[The audit](window.py) regenerates the weekly adapter and holds its shifts fixed. Z3 minimises the later end of any pair that gives a wrong answer. That end is the smallest window containing the pair. DotNetProve checks the compiled decision through the preceding slot and replays a failure at the proposed boundary. Because shorter windows admit a subset of the same inputs, the two checks establish minimality. Plane then searches again for the wider caller and checks the replacement.

Run with Z3 and dotnet-prove on PATH. Both arguments use five-minute slots. The first two commands audit the seven-day and ten-minute rules respectively. The third emits the repaired client.

```sh
python3 window.py --slots 2016
python3 window.py --slots 2
folder=$(mktemp -d)
python3 turnaround.py --slots 2016 --derive --window 2017 --emit "$folder/app"
python3 -m unittest verify_window
```

The [saved audit](rooms/window.json) records the old shifts, proof hashes, failing pair and replacement. The ten-minute rule survives the full 365-day search limit. That conclusion needs fresh evidence for the larger domain even though the shifts stay the same. The proof covers integer decisions. Separate timestamp tests exercise the failing pair in both orders, a different room and an out-of-window booking.

## Can a second caller skip the search?

The [local catalogue](rooms/catalogue.json) holds three verified adapters for five-minute slots. Lookup requires the exact turnaround and chooses the smallest verified window that covers the request. Every pair allowed in a shorter window also fits in the longer one. The requested limit still goes into the timestamp caller.

| Turnaround | Requested window in slots | Result |
| --- | ---: | --- |
| Ten minutes | 2,017 | Reuse the adapter verified through 105,120 |
| Seven days | 2,016 | Reuse the original weekly adapter |
| Seven days | 2,017 | Reuse the repaired adapter |
| Seven days | 2,018 | No saved evidence covers this window |

Try it from this directory with Python alone. The second command reports `outsideEvidence`, exits with status 1 and emits no source.

```sh
folder=$(mktemp -d)
python3 catalogue.py --slots 2 --window 2017 --emit "$folder/app"
python3 catalogue.py --slots 2016 --window 2018
```

To add a fifteen-minute rule to a scratch copy, put Z3 and dotnet-prove on PATH. The first lookup below derives and checks the new source. The second reuses it without running external tools.

```sh
cp rooms/catalogue.json "$folder/local.json"
python3 catalogue.py --catalogue "$folder/local.json" --slots 3 --window 2020 --learn
python3 catalogue.py --catalogue "$folder/local.json" --slots 3 --window 2018
python3 -m unittest verify_catalogue
```

This is a trusted, single-writer experiment. Lookup compares the stored checks and hashes against the current proof inputs, scalar lineage and assembled client at the recorded bound. These hashes detect changes. They cannot authenticate an untrusted catalogue. To regenerate the three starting entries from scratch, use `python3 catalogue.py --rebuild --catalogue "$folder/fresh.json"`. The proofs cover integer decisions. The timestamp conversion still relies on tests.

## Can we widen the proof before generating code?

With `--learn`, catalogue.py now tries each distinct adapter for the same gap, widest verified window first. Try a seven-day turnaround in a 2,018-slot window against a copy of the original catalogue.

```sh
folder=$(mktemp -d)
cp rooms/catalogue.json "$folder/local.json"
python3 catalogue.py --catalogue "$folder/local.json" --slots 2016 --window 2018 --learn
python3 catalogue.py --catalogue "$folder/local.json" --slots 2016 --window 2018
```

The first call reports `reverified`. The compiled proof covers the existing source over a larger input domain. The second reports `retrieved` and runs offline. If the only candidate is the original weekly adapter, the prover replays the failing booking pair before Plane searches for a replacement. Inconclusive evidence stops the run and leaves the catalogue intact.

## From a prompt to a recipe

> Check room booking conflicts over 7 days with 15 minutes between bookings in 5-minute slots.

The [prompt grammar](prompt.py) recognises booking requests and an exact-text duplicate search. For bookings supply a window, minimum gap and grid in any order, exactly once. A week means seven elapsed 24-hour days. Unrecognised clauses, duplicate requirements and values that would require rounding stop resolution. The grammar fixes half-open intervals and the five-minute grid.

```text
request  ::= (intent clause+ | duplicates) ["."]
duplicates ::= "find the first duplicate reference pair in input order using exact text" [budget]
budget ::= "for" integer "references within" integer "microseconds and" integer "allocated bytes" [mix] ["including hybrids"]
mix ::= "with" percent "early," percent "late and" percent "unique"
intent   ::= ("check" | "detect") ("room booking conflicts" | "room clashes")
           | "find the first conflicting room booking pair in input order"
clause   ::= ("over" | "for") duration
           | "with" ["at least"] duration ("between bookings" | "turnaround")
           | "in" integer ("-" | " ") ("minute" | "minutes") "slots"
duration ::= integer ("minute" | "hour" | "day" | "week") ["s"]
```

The prompt describes the required decision. It says nothing about how to implement it. The [resolver](compose.py) tries the whole contract first. For a pair request the following rule handles a miss.

```mermaid
flowchart TD
    A["Same room, 3 slots between bookings, 2016-slot window"] --> B{"Whole recipe covered?"}
    B -->|Yes| C["Return source and evidence"]
    B -->|No| D{"Can existing source pass a wider proof?"}
    D -->|Yes| C
    D -->|No candidate or confirmed failure| E["Resolve zero-gap overlap"]
    D -->|No candidate or confirmed failure| F["Find outward shifts and generate C#"]
    E --> G["Reuse ranked overlap and its scalar"]
    G --> H["Check compiled composition against original gap"]
    F --> H
    H -->|Proved| I["Register the whole recipe"]
```

The first request below builds the missing adjustment with Z3 and checks the composition with DotNetProve. The second has a different word order and unit. It retrieves the same source offline. The last command should print nothing.

```sh
folder=$(mktemp -d)
cp rooms/catalogue.json "$folder/local.json"
python3 compose.py 'Check room booking conflicts over 7 days with 15 minutes between bookings in 5-minute slots.' --catalogue "$folder/local.json" --build --emit "$folder/app"
python3 compose.py 'Detect room clashes in 5 minute slots with at least 15 minutes turnaround for 1 week' --catalogue "$folder/local.json" --emit "$folder/again"
diff -r "$folder/app" "$folder/again"
```

Without `--build` the resolver only reads saved evidence. An incomplete recipe prints the matched child and missing leaf, exits with status 1 and emits no source. Pair generation is limited to outward endpoint shifts. The compiled proof covers the integer composition. A test that drops one extension fails that proof even though the reused overlap implementation still passes its own checks.

## Can a complete recipe become a child?

> Find the first conflicting room booking pair in input order over 7 days with 15 minutes between bookings in 5-minute slots.

Here "first" means the lowest zero-based first index, then the lowest second index. There is no timestamp sort. One invalid booking invalidates the whole line, even if two earlier bookings clash. An empty list or a valid singleton returns `free`.

The [list resolver](booking_list.py) asks for the existing pair recipe. It reuses the pair decision, adds a pair cursor and replaces the console entry point. Three possible loops call the same pair decision. The letters below stand for identical five-minute bookings in rooms A and B respectively.

| Input | Required answer | What went wrong |
| --- | --- | --- |
| A, B, A | 0,2 | Comparing neighbours missed the only conflict |
| A, B, B, A | 0,3 | Visiting pairs by second index returned 1,2 first |

The loop that visits pairs by first index passed 4,692 comparisons for a fifteen-minute gap. These include all 4,681 lists of length zero through four drawn from eight sample bookings, plus eleven targeted cases. The reference enumerates all conflicts and takes their minimum. The client stops at its first match after validating the input.

The catalogue records **tested** for the parent. The child's integer proof cannot establish traversal order, input parsing or rejection of invalid lists. A parent hit checks the original child proof, cursor evidence, source hashes, assembled client and test examples before returning source offline.

Run from this directory with the pair experiment's prerequisites. The first command after setup builds the pair. The next reuses it as a child. The final lookup retrieves the completed parent.

```sh
folder=$(mktemp -d)
cp rooms/catalogue.json "$folder/local.json"
rules='over 7 days with 15 minutes between bookings in 5-minute slots'
request="Find the first conflicting room booking pair in input order $rules"
python3 compose.py "Check room booking conflicts $rules" --build --catalogue "$folder/local.json"
python3 compose.py "$request" --build --catalogue "$folder/local.json"
python3 compose.py "$request" --catalogue "$folder/local.json" --emit "$folder/app"
a='7,2026-12-14T00:00:00+00:00,2026-12-14T00:05:00+00:00'
b='8,2026-12-14T00:00:00+00:00,2026-12-14T00:05:00+00:00'
printf '%s\n' "$a;$b;$a" "$a;$b;$b;$a" | dotnet run -c Release --project "$folder/app" -- 2026-12-14T00:00:00+00:00
```

## Can we check the traversal independently of the booking rule?

For four items, the cursor should ask about these pairs in order, stopping at the first true answer.

```text
(0,1) → (0,2) → (0,3) → (1,2) → (1,3) → (2,3) → done
```

[PairCursor](rooms/PairCursor.cs.txt) takes a count and a callback. Its compiled [transition checks](rooms/CursorProof.cs.txt) use an arbitrary non-negative Int32 count. They establish five properties.

| Check | Obligation |
| --- | --- |
| Start | The initial position is active exactly when there are at least two items. |
| FirstIsLeast | No valid pair precedes (0,1). |
| StopExactlyOnMatch | The stop signal agrees with either possible answer from the callback. |
| ProgressOrEnd | After a miss the next position is a strictly later valid pair, or we just visited the last pair. |
| NoSkippedPair | Pick any valid later pair. After a miss the cursor must still be active and cannot have passed that pair. |

The last property catches a subtle error. Change the cursor to advance two places in a row whenever the list has at least six items and both places exist. It still makes progress. It also jumps from (0,1) to (0,3), skipping (0,2). DotNetProve refuted the last check and replayed a failing input.

The induction argument is short. Begin at the least pair. After each miss, strict progress prevents repeats and the last property prevents skipping any remaining pair. The set is finite. With a returning callback, applying those transitions must reach the first match or exhaust the pairs.

The proof covers the compiled transition functions. The [driver test](rooms/CursorCases.cs.txt) separately exercises the actual loop with all 1,100 Boolean answer patterns across counts zero through five, checking every callback index, the return value and the exact number of calls. The parent still carries **tested** evidence. The loop wiring and console have no end-to-end proof.

With dotnet-prove on PATH, regenerate the [saved evidence](rooms/cursor.json) and run the mutation and integration checks.

```sh
python3 cursor.py
python3 -m unittest verify_cursor verify_list
```

Previously built parent records lack cursor evidence. Use a fresh copy of the original pair catalogue when repeating the list experiment.

## Can another domain use the same cursor?

> Find the first duplicate reference pair in input order using exact text.

Suppose an invoice import contains `A, B, B, A`. The first duplicate encountered while reading left to right is B. Our contract instead asks for the lowest first index, breaking ties on the second. That makes the answer `0,3` for A. A change to the meaning of “first” would change which cursor we could reuse.

Both the booking and [reference](references.py) recipes request zero-based lexicographic pair order. They emit byte-identical `PairCursor.cs` and link to the same [compiled transition evidence](rooms/cursor.json). The new application needs just three files, the cursor, a console entry point and its project file. It can build from an empty pair catalogue.

The new question is when two references count as equal.

| Candidate | Counterexample | Required result |
| --- | --- | --- |
| Ignore case | `A` and `a` | Unique |
| Trim before comparing | `A` and `A` followed by a space | Unique |
| Exact ordinal comparison | Passed 3,913 cases | Tested |

The reference oracle groups equal text and selects the smallest pair of positions. It covers every list of length zero through five over five example strings, plus seven targeted cases. The evidence for equality and the console is experimental. Only the cursor's transition proof carries over.

Run from this directory with Python and .NET 10. No solver is needed. Each input line is a tab-separated list. A blank line contains no references. An empty field in a nonempty list invalidates the line.

```sh
folder=$(mktemp -d)
python3 -c 'from pathlib import Path; import catalogue,sys; catalogue.save(Path(sys.argv[1]),[])' "$folder/local.json"
request='Find the first duplicate reference pair in input order using exact text'
python3 compose.py "$request" --catalogue "$folder/local.json" --build
python3 compose.py "$request" --catalogue "$folder/local.json" --emit "$folder/app"
printf 'A\tB\tB\tA\n001\t1\nA\ta\nA\tA\t\n' | dotnet run -c Release --project "$folder/app"
```

Expect `0,3`, `unique`, `unique` and `invalid`. The cursor may compare every pair. Reusing a verified traversal leaves the question of whether it is efficient enough for a large import open.

## Can a budget change the source Plane chooses?

For a list of 1,024 invoices, ask for the same duplicate rule under two different budgets. Run from this directory with Python. The [selector](cost.py) reads the [recorded experiment](performance/observed.json) offline.

```sh
folder=$(mktemp -d)
request='Find the first duplicate reference pair in input order using exact text for 1024 references within'
python3 compose.py "$request 100 microseconds and 32768 allocated bytes" --emit "$folder/fast"
python3 compose.py "$request 5000 microseconds and 128 allocated bytes" --emit "$folder/lean"
python3 compose.py "$request 100 microseconds and 128 allocated bytes"
```

The first request emits a dictionary search. The second emits the pair cursor. The last exits with status 1 and explains which limit each candidate exceeded. Neither limit can compensate for missing the other. If several candidates qualify, the lowest worst median wins. An unmeasured list size yields no source.

### Check the contract first

A dictionary can remember the first position of each reference. Returning as soon as a key repeats gives (1,2) for A, B, B, A. The contract requires (0,3). The [corrected version](performance/Search.cs.txt) keeps the pair with the smallest first index. When that index is zero, no later pair can improve it. A tie keeps the earlier second index.

The early-return mutation failed before timing. Both accepted consoles passed the same 3,913 comparisons. Only the cursor variant inherits the cursor transition evidence. The dictionary has experimental evidence for its behaviour.

### What the numbers cover

The [harness](performance/Measure.cs.txt) timed the search on prebuilt arrays of equal-length invoice references in Release on .NET 10.0.5, macOS Arm64, with tiered compilation disabled. Each cell below is the median of nine batch averages after warmup, in microseconds per search. Early means a duplicate in the first two positions and late means a duplicate in the last two.

| References | Search | Unique | Early | Late | Allocated bytes per search |
| ---: | --- | ---: | ---: | ---: | ---: |
| 16 | Cursor | 0.518 | 0.010 | 0.521 | 88 |
| 16 | Dictionary | 0.153 | 0.076 | 0.162 | 608 |
| 128 | Cursor | 30.585 | 0.012 | 40.136 | 88 |
| 128 | Dictionary | 1.061 | 0.137 | 1.071 | 3,800 |
| 1,024 | Cursor | 1,945.865 | 0.010 | 1,977.969 | 88 |
| 1,024 | Dictionary | 8.891 | 0.593 | 9.035 | 31,016 |

The selector checks the slowest of the three medians and the largest measured per-call allocation. Allocation is managed memory allocated on the calling thread. Input parsing, output, startup and peak memory are outside this measurement. These are filters on one machine's observations. They cannot guarantee a deadline on another workload or machine.

Run `python3 cost.py > "$folder/fresh.json"` with .NET 10 to repeat the checks and measurements. The default selector uses the checked-in record. Its hashes bind the source, test cases, harness and saved measurements. Changing any of them requires fresh evidence.

## Can one unusual import change the choice?

Keep the source candidates, list size and budgets fixed. Change only the proportion of imports with an immediate duplicate.

```sh
request='Find the first duplicate reference pair in input order using exact text for 128 references within 5000 microseconds and 32768 allocated bytes'
python3 compose.py "$request with 90% early, 5% late and 5% unique"
python3 compose.py "$request with 99.6% early, 0.2% late and 0.2% unique"
```

Early and late mean duplicates in the first two and last two positions respectively. Percentages describe **imports**, each containing the specified number of references. Give all three percentages to at most two decimal places, totalling exactly 100%.

The first request selects the dictionary. The second selects the cursor. Both candidates must still pass the original time and allocation limits across all three shapes, including those assigned zero weight. The time limit also applies to any matching batch measurement.

### Test the prediction

The first estimate weights the three separately measured medians by their proportions. To challenge it, the [mixed harness](performance/Mixed.cs.txt) shuffles 1,000 distinct prebuilt imports, checks each result, warms up three times and times nine passes. These are synthetic workloads. The table shows median batch time divided by 1,000, in nanoseconds per search, from the [recorded run](performance/mixed.json).

| References | Early / late / unique counts | Cursor | Dictionary | Predicted | Faster |
| ---: | --- | ---: | ---: | --- | --- |
| 16 | 500 / 250 / 250 | 286 | 179 | Dictionary | Dictionary |
| 128 | 900 / 50 / 50 | 3,215 | 326 | Dictionary | Dictionary |
| 128 | 996 / 2 / 2 | 129 | 342 | Dictionary | Cursor |
| 128 | 999 / 0 / 1 | 46 | 172 | Cursor | Cursor |
| 1,024 | 990 / 5 / 5 | 18,863 | 712 | Dictionary | Dictionary |
| 1,024 | 999 / 0 / 1 | 2,008 | 745 | Dictionary | Dictionary |
| 1,024 | 1,000 / 0 / 0 | 16 | 643 | Cursor | Cursor |

At 996 early duplicates in 1,000 imports of 128 references, weighting predicted 153 ns for the cursor and 141 ns for the dictionary. The measured order reversed. A second run gave 133 ns and 172 ns respectively. The winner repeated even though the size of the advantage varied.

Plane uses `measuredBatch` for an exact size and mix match and labels an unseen mix `weightedEstimate`. An unseen size still gets no source. With no mix, the original worst-median ranking applies. Run `python3 mixed.py` to repeat the experiment. It disables batch lookup while predicting, so the saved answer cannot feed the prediction.

## Can we combine the searches?

Suppose most imports begin with the same reference twice. Why allocate a dictionary before comparing the first two entries?

[The generator](hybrid.py) tries checking one, four or sixteen pairs before falling back to the full dictionary search. Each shortcut starts at (0,1), keeps the first index at zero and increases the second index. A match there is safe to return immediately. On a miss the dictionary starts again at zero so it can find duplicates across the boundary.

Searching the first few **items** can give a different answer from searching the first few **pairs**. Searching all pairs in the first three items of A, B, B, A returns (1,2) and misses (0,3). That candidate failed before timing. All five remaining implementations passed 4,144 comparisons each, including duplicates on either side of each cutover.

Try this offline from the intervals directory. The additional words at the end opt into the five-candidate experiment. Omit them to reproduce the two-candidate baseline.

```sh
folder=$(mktemp -d)
request='Find the first duplicate reference pair in input order using exact text for 1024 references within 100 microseconds and 32768 allocated bytes'
python3 compose.py "$request with 99% early, 0.5% late and 0.5% unique including hybrids" --emit "$folder/app"
printf 'A\tB\tB\tA\nC\tD\tC\n' | dotnet run -c Release --project "$folder/app"
```

The selected one-pair shortcut returns (0,3) and (0,2). It allocates zero managed bytes on the immediate hit in this run. The fallback still allocated 31,016 bytes for 1,024 references, so a 128-byte limit rules it out. The emitted hybrid has test evidence. It implements its own short loop and cannot inherit the cursor's transition proof.

### Where does the shortcut stop working?

The [seven mixed workloads](performance/hybrid.json) all favoured a hybrid in this run. At 1,024 references with 990 immediate hits, five late duplicates and five unique lists per thousand, the one-pair shortcut took 119 ns per search against 740 ns for the dictionary and 19,637 ns for the cursor. The baseline candidates were timed again alongside the hybrids.

Every early duplicate in this experiment was at (0,1). A [separate position experiment](performance/positions.json) moved the matching pair around in lists of 128 references. These are median batch times in nanoseconds per search.

| Match | Cursor | Dictionary | First 1 | First 4 | First 16 |
| --- | ---: | ---: | ---: | ---: | ---: |
| (0,1) | 17 | 221 | 4 | 4 | 4 |
| (0,16) | 80 | 266 | 293 | 283 | 58 |
| (0,17) | 81 | 373 | 315 | 328 | 324 |
| (1,2) | 468 | 1,332 | 1,510 | 1,369 | 1,343 |
| Unique | 30,039 | 1,264 | 1,751 | 1,362 | 1,399 |

One position beyond the shortcut, the cursor won. On unique lists the dictionary won. Small differences between prefix widths may be timing noise. The selector still interprets “early” as exactly (0,1). The position experiment is a separate challenge and does not feed the ranking.

Run `python3 hybrid.py` to repeat the main experiment and `python3 positions.py` to repeat the position check against the recorded candidate hashes. Both use local .NET Release builds. The results describe these inputs and this machine.

## Can Plane learn where to switch?

The [cutover experiment](cutover.py) uses synthetic imports of 128 references. It observes where the first duplicate occurs in 1,000 training imports. If the pair is (0,7), a shortcut that checks seven pairs could catch it. If the pair is (1,7), no first-row shortcut can. Each distinct observed second index paired with zero supplies one candidate width. The plain dictionary represents zero checks.

The [training run](performance/training.json) contained 709 first-row matches, 148 matches elsewhere and 143 unique lists. The generator deliberately concentrated first-row matches at indices 1 through 9. Plane tried those nine widths and the dictionary, timed them on the training imports and selected nine checks. That source passed 4,144 behavioural comparisons. A saved digest binds the choice to the training results, source, cases and timing harness.

The [evaluation](performance/holdout.json) kept the choice fixed for two fresh batches of 1,000 imports each. The first used a different seed and the same distribution. The second moved every duplicate away from index zero. Both used new reference values.

| Search | Same distribution, ns per import | No first-row matches, ns per import |
| --- | ---: | ---: |
| Dictionary | 583 | 1,253 |
| Cursor | 6,492 | 17,711 |
| First 1 | 500 | 1,307 |
| First 4 | 482 | 1,300 |
| First 16 | 388 | 1,289 |
| **Frozen first 9** | **371** | **1,333** |

The [Release harness](performance/Cutover.cs.txt) checks each candidate's answer on every import before timing. It rotates candidate order by seeded shuffle in one process and reports the median of eleven batch averages after three warmups. Timing excludes parsing and data generation. The small difference between nine and sixteen checks is weak evidence for that exact width. The useful finding is that the shortcut helped on one distribution and cost time on the other.

Run these steps from the intervals directory. Training and evaluation require .NET 10. Emitting the frozen client needs only Python.

```sh
folder=$(mktemp -d)
python3 cutover.py > "$folder/training.json"
python3 cutover.py --frozen "$folder/training.json" > "$folder/holdout.json"
python3 cutover.py --frozen "$folder/training.json" --emit "$folder/app"
python3 -m unittest verify_cutover
```

Use `performance/training.json` with `--frozen` to reproduce the saved choice. Fresh training may select a different width. This spike optimises measured time for these synthetic lists. It makes no allocation guarantee and leaves the budgeted prompt selector's candidate set unchanged.

## Can Plane notice a change without trying both implementations?

Every completed search gives us a useful observation. If the first duplicate is (0,6), the nine-comparison shortcut would have found it. If the answer is (1,2) or unique, it would have fallen back to the dictionary. Even while running the dictionary alone we can count how often the shortcut would have succeeded.

The [adaptive client](performance/Adaptive.cs.txt) starts with the shortcut enabled. Each search runs one strategy and updates two counters afterwards. A decision applies to the next 32 valid imports on that stream. An invalid line never enters the search. Use one instance per sequential stream.

| Hits in the last completed block of 32 | Next block |
| --- | --- |
| 0 to 4 | Dictionary only |
| 5 to 7 | Keep the current strategy |
| 8 to 32 | Try the first nine pairs before the dictionary |

[Calibration](adaptive.py) uses the earlier timing difference at zero hits and at 729 hits per thousand. Linear interpolation estimates a break-even hit rate of about 20%. The 32-import blocks and five percentage points of margin on either side are experimental choices. Hit rate is a proxy for cost. It doesn't capture how far down the list the dictionary searches.

### Does switching pay for itself?

The [stream harness](performance/Stream.cs.txt) compares both fixed strategies with the adaptive client on fresh synthetic imports of 128 references. It checks each result against the generated answer. A separate Python replay checks the switch decisions. Timing includes the adaptive counters and excludes input creation and parsing. Each pass starts with fresh state.

| Stream | Dictionary | Frozen nine checks | Adaptive |
| --- | ---: | ---: | ---: |
| Long phases, 2,021 imports | 876 ns | 839 ns | 836 ns |
| Alternating every 32 imports, 1,024 imports | 857 ns | 848 ns | 905 ns |

These are [local median times per import](performance/adaptive.json) across three runs of eleven timed passes each. The first stream lost its early matches after 503 imports. The client disabled the shortcut after 544. Early matches returned after 1,512 imports and the shortcut came back after 1,536. The small difference from the frozen strategy changed sign across runs.

On the alternating stream each completed block described precisely the wrong workload for the next block. The policy changed state 31 times including the final boundary. It was slower than both fixed strategies in all three runs. The experiment gives us a way to detect change, but little reason to enable this policy by default.

Run from this directory. The first command repeats the experiment. The second checks the saved evidence and emits the tested client offline. Its input format is one tab-separated list per line.

```sh
folder=$(mktemp -d)
python3 adaptive.py > "$folder/fresh.json"
python3 adaptive.py --emit "$folder/app"
printf 'A\tB\tB\tA\nA\tB\n' | dotnet run -c Release --project "$folder/app"
python3 -m unittest verify_adaptive
```

The client passed 4,144 behavioural examples. The switch policy has test coverage only. The experiment leaves the normal recipe selector unchanged.

## When should Plane stop trusting the previous block?

The previous policy predicts whether the next 32 imports will often contain a duplicate of the first ID among the next nine IDs. On a fresh alternating stream it got 47 of 48 blocks wrong.

[Guarded search](guarded.py) scores each forecast against completed results. Eight or more shortcut opportunities favour the prefix, four or fewer favour the dictionary. Intermediate blocks leave the forecast and score unchanged. Once four scores exist, three or more misses in the last four pause switching. The client uses the frozen prefix while still scoring forecasts. One or fewer misses resume adaptation.

Each synthetic import contains 128 IDs. Times are local nanoseconds per import excluding I/O, rounded from the median of three runs with 11 timed passes each. Switches count changes between blocks that actually received input.

| Workload | Dictionary | Frozen | Adaptive | Guarded | Switches, adaptive → guarded |
| --- | ---: | ---: | ---: | ---: | ---: |
| Long phases | 1035 | 983 | 964 | 952 | 2 → 2 |
| Change every 32 imports | 1012 | 971 | 1026 | 974 | 46 → 2 |
| Alternation then long phases | 1083 | 1060 | 1033 | 1054 | 16 → 4 |
| Change every 47 imports | 1008 | 988 | 996 | 971 | 32 → 4 |

The guard beat ordinary adaptation in all three alternating runs. During recovery it took 96 stable imports to resume switching. Fewer switches still gave a worse median there. The score measures shortcut opportunities. Only the benchmark measures elapsed time.

The compiled decisions matched the Python replay and the client passed 4,144 behavioural examples. To rerun, or emit from the [saved evidence](performance/guarded.json) independently, use:

```sh
folder=$(mktemp -d)
python3 guarded.py > "$folder/fresh.json"
python3 guarded.py --emit "$folder/app"
printf 'A\tB\tB\tA\nA\tB\n' | dotnet run -c Release --project "$folder/app"
python3 -m unittest verify_guarded
```

## Which search should run while forecasts are unreliable?

A run of alternating blocks can make the last block a bad predictor even when the overall mix stays steady. [This experiment](fallback.py) keeps the same pause and recovery decisions in three clients. While paused, one always uses the nine-check prefix, one always uses the dictionary, and one counts shortcut opportunities across the previous two complete blocks. The earlier break-even estimate of 19.98% gives a threshold of 13 hits in 64 imports for choosing the prefix.

For 48 blocks, every other block has zero hits. The intervening blocks contain eight hits (rare), 24 (frequent), or eight for the first half and 24 for the second (changing). Each history then branches into 12 blocks of either zero or 24 hits. The paired clients must agree on their choice for the first block after the split, before seeing its contents.

Local median ns per import over the **whole stream**, including recovery. Three runs per stream, each with 11 timed passes. The last column counts only paused blocks.

| History and ending | Prefix | Dictionary | Pooled | Pooled choices, prefix / dictionary |
| --- | ---: | ---: | ---: | ---: |
| Rare, low | 1385 | 1408 | 1352 | 0 / 47 |
| Rare, high | 1138 | 1142 | 1128 | 3 / 45 |
| Frequent, low | 1075 | 1100 | 1089 | 45 / 2 |
| Frequent, high | 836 | 912 | 875 | 48 / 0 |
| Changing, low | 1397 | 1339 | 1340 | 24 / 23 |
| Changing, high | 1069 | 1094 | 1083 | 27 / 21 |

The pooled client switched searches during a pause when the mix changed. Its timing advantage is inconclusive. On rare-low it made exactly the dictionary client's choices, yet their medians differed by 56 ns. On frequent-high it matched the prefix client's choices and ran 39 ns slower. Separate compiled methods, bookkeeping and run variation can affect these comparisons. Keep the selector experimental.

The [saved evidence](performance/fallback.json) includes all runs and the decisions before each block. For example, `D!PDP` means the forecast was dictionary, switching was paused, and the three clients used prefix, dictionary and prefix respectively. The harness checks all three answers against the generated inputs. The pooled CLI also passed 4,144 behavioural examples.

```sh
folder=$(mktemp -d)
python3 fallback.py > "$folder/fresh.json"
python3 fallback.py --emit "$folder/app"
python3 -m unittest verify_fallback
```

## How expensive is choosing a search?

[Replay](replay_cost.py) takes the six saved workloads and their decisions from the fallback experiment. Before timing, it checks each policy against the saved choices and every search against the expected duplicate indices. It then separates two questions.

* **What did the choices cost?** One compiled loop executes each plan, reading one recorded choice per block of 32 imports. A fourth label repeats the pooled choices with an independent copy of the plan.
* **What did deciding cost?** Each policy reads the known results, counts hits and updates its forecast. The timed loop includes reading the decision and accumulating a checksum. It processes 128 copies of the stream with fresh policy instances allocated before timing.

Local ns per import, median of three runs with 15 shuffled timed passes each. The last column is the largest absolute difference between pooled and replica timings within any one run.

| History and ending | Prefix plan | Dictionary plan | Pooled plan | Replica | Pooled decision loop | Largest replica gap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Rare, low | 1318 | 1305 | 1319 | 1315 | 1.79 | 14 |
| Rare, high | 1111 | 1112 | 1111 | 1107 | 1.69 | 5 |
| Frequent, low | 1045 | 1100 | 1038 | 1037 | 1.87 | 211 |
| Frequent, high | 841 | 888 | 840 | 839 | 1.74 | 3 |
| Changing, low | 1257 | 1282 | 1258 | 1259 | 1.85 | 15 |
| Changing, high | 1049 | 1062 | 1038 | 1029 | 1.71 | 48 |

Frequent-high gives a useful check. Prefix and pooled made identical decisions and both beat the dictionary in every run. Frequent-low shows why saving individual runs matters. The pooled and replica medians differ by 0.477 ns. In run two the identical plans differed by 210.655 ns.

The decision loops across all three policies had medians of 1.61 to 1.93 ns. Adding those figures to replay times would give a misleading estimate of live performance. Replay pays for plan lookup and the separate decision loop reads an array of known results. The [recorded runs](performance/replay-cost.json) give us little reason to attribute the earlier large differences to scoring alone.

```sh
python3 replay_cost.py > "$(mktemp)"
python3 -m unittest verify_replay_cost
```

## When should Plane decline to choose?

A small timing lead can disappear when we run exactly the same search again. [Paired replay](paired.py) keeps all six measurements from each shuffled round together. Four plans come from the previous experiment, including the identical pooled and replica plans. Two more always run the prefix or always run the dictionary. Every plan must produce the expected duplicate indices before timing begins.

We fixed the rule before timing. A plan must save at least 3% of the slower plan's time in at least 11 of 15 rounds **in each of three runs**. We also take the median absolute percentage gap between the identical plans in each run. If any median reaches 3%, we withhold all preferences for that workload. These thresholds describe a practical experiment. They carry no statistical confidence guarantee.

The table shows rounds where always using the prefix saved at least 3% against always using the dictionary. The gap column is the largest of the three control medians.

| Workload | Qualifying rounds per run | Control gap | Outcome |
| --- | --- | ---: | --- |
| Rare, low | 3 / 3 / 2 | 2.78% | Inconclusive |
| Rare, high | 8 / 6 / 5 | 2.04% | Inconclusive |
| Frequent, low | 7 / 10 / 10 | 4.00% | Noise veto |
| Frequent, high | 14 / 15 / 14 | 4.47% | Noise veto |
| Changing, low | 3 / 2 / 5 | 2.52% | Inconclusive |
| Changing, high | 9 / 6 / 9 | 4.49% | Noise veto |
| Separate early duplicate control | 15 / 15 / 15 | 2.86% | Prefer prefix |

Frequent-high shows why the control matters. The prefix cleared the speed threshold in 43 rounds, but even identical work varied too much. All comparisons between fallback policies were inconclusive across the [six original streams](performance/paired.json). That leaves their relative performance unresolved.

After observing those results we added a [separate positive control](performance/positive.json) with 30 early duplicates in every 32 imports. The rule stayed fixed. Always checking the prefix beat always using the dictionary in all 45 rounds. The three guarded plans made identical choices throughout and the rule declined to rank them. This demonstrates sensitivity to a large difference on this synthetic workload. The default selector remains unchanged.

Run the saved decisions offline or repeat the measurements in a temporary directory.

```sh
python3 paired.py --check
python3 paired.py --positive --check
python3 -m unittest verify_paired
folder=$(mktemp -d)
python3 paired.py > "$folder/paired.json"
python3 paired.py --positive > "$folder/positive.json"
```

## Can a recipe reuse a timing result?

Suppose two clients both find the first duplicate pair in a list of references. One builds a dictionary immediately. The other first checks whether the first reference matches any of the next nine. We have a reason to prefer the second client on one particular workload. How do we stop that preference travelling everywhere the code does?

The optional [performance scope](performance/early-scope.json) records the target runtime, OS, architecture and tiered compilation setting, plus the size, seed and hash of the ordered duplicate positions in the benchmark. This is a declaration of the intended benchmark target. Plane does not profile the host or infer a customer's workload from the prompt.

```sh
folder=$(mktemp -d)
python3 compose.py 'find the first duplicate reference pair in input order using exact text' \
  --performance-scope performance/early-scope.json --emit "$folder/app"
printf 'A\tB\tB\tA\nA\tB\n' | DOTNET_TieredCompilation=0 dotnet run -c Release --project "$folder/app"
python3 -m unittest verify_preference
```

The recipe hash includes the scope. [Selection](preference.py) checks both source trees against a [separate behavioural record](performance/qualified.json). Each passed the same 4,144 examples. Run `python3 preference.py` to repeat these checks. A stale qualification blocks emission.

For the early fixture, the prefix saved at least 3% in all 45 paired rounds. The recipe returns both candidate hashes, the timing receipt, the decision and the selected source hash. Change the target or workload and `preference.preferred` becomes null. Missing or stale timing evidence, inconclusive rounds and a failed noise control have the same effect. Both clients remain eligible. The CLI emits the dictionary by convention when it cannot rank them.

This compares the search methods on synthetic inputs. It gives no end-to-end latency guarantee. The option applies only to the unbudgeted exact-text duplicate recipe. Existing budget checks and ordinary requests are unchanged.

## Does the fastest search make the fastest import?

The previous recipe starts the clock with 128 references already in an array. The caller has a tab-separated line. The [parent recipe](import_line.py) splits the line, rejects empty fields, calls the selected search and formats the answer. The benchmark runs the same C# methods the CLI emits. Reading and writing the console happens outside the measurement.

The parent checks the child's [behavioural evidence](performance/qualified.json) and records its digest. Each assembled client then passed 4,144 examples through the CLI, including invalid fields and competing duplicate pairs. The [composition record](performance/import-qualified.json) binds that child evidence to both new source trees. Changing the joining code requires a fresh check even if the searches are untouched.

The parent ranks its candidates using only [import timings](performance/import-time.json). The threshold is still a 3% saving in 11 of 15 rounds in each of three runs. The control calls the same prefix method under a second label.

| Workload | Rounds favouring prefix | Largest median control gap | Parent decision |
| --- | --- | ---: | --- |
| Early | 15 / 15 / 15 | 3.30% | Noise veto |
| Frequent-high | 9 / 6 / 8 | 2.42% | Inconclusive |

On early inputs the prefix beat the dictionary in every round. The first run also measured a 3.30% median difference between identical calls. The predeclared rule vetoed the preference. This leaves both candidates eligible. The dictionary is the default, with no claim that it won. A missing import timing record has the same effect, even when the search-only record prefers the prefix.

Compare the two resolutions for the same prompt. The scope files differ only by the parent's `surface` field.

```sh
request='find the first duplicate reference pair in input order using exact text'
folder=$(mktemp -d)
python3 compose.py "$request" --performance-scope performance/early-scope.json
python3 compose.py "$request" --performance-scope performance/import-scope.json --emit "$folder/app"
printf 'A\tB\tB\tA\nA\tB\n' | DOTNET_TieredCompilation=0 dotnet run -c Release --project "$folder/app"
python3 import_line.py > "$folder/qualification.json"
python3 import_line.py --measure > "$folder/timings.json"
python3 -m unittest verify_import_line
```

The last two experiments use the checked-in child evidence. Measurement also checks the saved composition qualification before running. This spike covers one level of composition and two synthetic workloads.

## What needs checking when only the output changes?

A caller now wants JSON Lines. For the input `A<TAB>B<TAB>B<TAB>A`, the old answer was `0,3`. The new answer is `{"status":"duplicate","first":0,"second":3}`. Both use the same zero-based pair. A unique list returns `{"status":"unique"}` and a line with an empty field returns `{"status":"invalid"}`.

The previous import method had no separate parser evidence. We first split parsing and formatting into their own C# files and established a [compact baseline](performance/compact-checks.json). Then we gave [the checker](recheck.py) only that baseline and the new requirement.

| Check | Compact to JSON Lines | Why |
| --- | --- | --- |
| Parser | Reuse 4,144 cases | Source, test harness and expected fields match |
| Both searches | Reuse existing qualification | The same search sources and contract are still required |
| Formatter | Run 194 cases | A different output contract changes the expected strings |
| Both assembled CLIs | Run 4,144 cases each | Both depend on the revised formatter |

The [JSON Lines record](performance/jsonl-checks.json) binds each parent to its source, test cases and child evidence. Changing only the parser test harness makes both parents due for review even if their emitted source is identical. Changing only the code connecting the components leaves the parser and formatter checks reusable. A deliberately substituted compact formatter failed its standalone JSON check before either parent ran.

Try a dry run, perform the outstanding checks and replay the new record offline.

```sh
folder=$(mktemp -d)
python3 recheck.py compact --check > "$folder/base.json"
python3 recheck.py jsonl --prior "$folder/base.json"
python3 recheck.py jsonl --prior "$folder/base.json" --check > "$folder/new.json"
python3 recheck.py jsonl --prior "$folder/new.json" --emit "$folder/app"
printf 'A\tB\tB\tA\nA\tB\nA\tA\t\n' | dotnet run -c Release --project "$folder/app"
python3 -m unittest verify_recheck
```

The recipe resolver also accepts `--output-format compact` or `--output-format jsonl` for the unbudgeted exact-text request. It checks the saved records before emission and defaults to the dictionary. The split clients have no timings of their own. The spike trusts locally produced test records. The checker can now rerun the search checks independently as described below.

## Does a change to one search affect its sibling?

Both import clients use the dictionary. Only one first checks whether the first field matches any of the next nine. Previously both clients depended on a single qualification covering both searches. A change to the nine comparisons also invalidated the client that never made them.

The [checker](recheck.py) now records each search separately. A parent references its own search, the parser and the formatter. Its qualification is the hash of that parent entry. The outer record still has a digest for detecting accidental changes to the file.

[The experiment](verify_siblings.py) changes C# source in memory, then builds and runs the affected clients against the JSON Lines baseline.

| Source edit | Search checks rerun | Assembled clients rerun |
| --- | --- | --- |
| Use instance string equality for the prefix comparisons | Prefix only | Prefix only |
| Remove the dictionary's initial capacity argument | Both | Both |
| Return reversed indices on a prefix hit | Prefix fails | None |

The first change ran 8,288 comparisons across the search and its caller. The shared change ran 16,576. Both reused parsing and formatting. Replaying the accepted prefix change required no further builds.

While a revision is pending, an unchanged sibling can still be emitted from its existing evidence. A dry run with outstanding work cannot produce a new complete record. The separate performance experiments retain their original records. These results cover the two split import clients and their examples, with no claim of exhaustive correctness.

```sh
python3 -m unittest verify_siblings verify_recheck
python3 recheck.py jsonl --prior performance/jsonl-checks.json
```

## What happens when someone finds a missing test?

Every reference in the original 4,144 import examples was at most three characters long. A deliberately faulty dictionary that compared only the first three characters passed them all. Give it `INV-001`, `INV-002`, through `INV-020`, then `INV-001` again. It reports positions `0,1`. The correct answer is `0,20`.

[The regression test](verify_examples.py) first runs the original suite against the altered C# source. It then adds [one example](performance/invoice-cases.json) without changing that source. The new search check catches the error before either complete client runs.

With the correct implementation, the same example adds one comparison for the parser, one for each search, one for the previously unseen formatter answer and one for each assembled client. **Six comparisons** extended the [baseline](performance/jsonl-checks.json) from 20,914 to 20,920 checks across the six components. A clean run produced a byte-identical [extended record](performance/invoice-checks.json). Both paths still compile and start six programs, so the comparison count alone says little about elapsed time.

```sh
folder=$(mktemp -d)
python3 recheck.py jsonl --prior performance/jsonl-checks.json --examples performance/invoice-cases.json
python3 recheck.py jsonl --prior performance/jsonl-checks.json --examples performance/invoice-cases.json --check > "$folder/extended.json"
python3 recheck.py jsonl --examples performance/invoice-cases.json --check > "$folder/full.json"
diff "$folder/extended.json" "$folder/full.json"
python3 recheck.py jsonl --prior "$folder/extended.json" --emit "$folder/app"
python3 -m unittest verify_examples
```

The examples file maps TSV input lines to compact expected answers for either output format. The record retains additions for later runs. The checker reconstructs the previous cases using today's source, harness and dependencies. If their hashes still match, it compares only new input and expected-answer pairs. Correcting an added answer triggers a fresh check. Changing source requires the full affected suite. The original baseline answers cannot be overridden by additions.

This optimisation assumes each input line is independent. Stateful policies that learn across imports would need evidence for the sequence and initial state. The standard resolver still uses its original fixtures. Use the extended record with `recheck.py --prior` to retain the invoice example.

## Which faults can the examples actually detect?

Suppose someone saves memory by storing a field position in a byte. All 4,145 existing examples still pass. A byte holds positions 0 through 255. Give the client 257 distinct fields followed by a repeat of field 256. The modified client reports `0,257` instead of `256,257`.

[The experiment](mutations.py) makes 11 deliberate faults in separate copies of the dictionary search. It also runs the original and a control that drops the initial dictionary capacity. Each C# client processes the baseline, the invoice case and 3,357 generated lines. A Python oracle enumerates index pairs in order and chooses the first exact match. It checks the existing expected answers too.

| Examples | Newly exposed changes |
| --- | --- |
| Original 4,144 | Ignore case, trim trailing spaces, normalise Unicode, take the first repeat, take the last tied match |
| Invoice line | Stop after 20 fields, truncate keys to three characters |
| Two strings with the same first 16 characters and different endings | Truncate keys to eight or 16 characters |
| `" A"` and `"A"` | Trim leading spaces |
| 258 fields with the final two equal | Store the first index in a byte |

The [saved results](performance/mutations.json) include disagreement counts and the first discrepancy for each variant. A greedy search picks the input that exposes the most remaining changes, preferring shorter inputs on ties. Three generated lines exposed the four surviving faults. The allocation control agreed with the original on all 7,502 inputs. Agreement on these examples cannot establish equivalence or predict coverage of other faults.

Applying the three lines to the [invoice record](performance/invoice-checks.json) ran 16 new comparisons. Only one formatter answer was new. A fresh run of 20,936 comparisons gave the same [extended record](performance/mutation-checks.json). The extra cases are opt-in. No mutated source is eligible for recipe selection.

```sh
folder=$(mktemp -d)
python3 mutations.py > "$folder/run.json"
diff performance/mutations.json "$folder/run.json"
python3 mutations.py --examples > "$folder/cases.json"
python3 recheck.py jsonl --prior performance/invoice-checks.json --examples "$folder/cases.json" --check > "$folder/checks.json"
diff performance/mutation-checks.json "$folder/checks.json"
python3 -m unittest verify_mutations
```

The export command reads the checked-in experiment and checks the source and examples against their saved hashes. Repeating the experiment compiles each variant locally.

## Can nine examples shortlist a search implementation?

The [mutation experiment](#which-faults-can-the-examples-actually-detect) left us with examples that separate plausible implementations. Could we run just those when indexing new source and reserve a full check for promising candidates?

[The indexer](fingerprint.py) freezes six distinct inputs that exposed faults in the baseline or invoice suite, plus the three generated witnesses. It compiles ten other C# clients and stores their [nine answers each](performance/fingerprints.json). A fingerprint hashes the ordered probe set and answers. A lookup checks the source hashes and compares the requested fingerprint against those observations offline.

The ten clients have different source hashes from the training variants. Several share code or implement similar mistakes. This is a small controlled test of one exact-text contract.

| Stage | Result |
| --- | --- |
| Nine probes | Rejected five candidates for pair ordering, case folding, culture-sensitive equality, trimming or key truncation |
| Full suite on the five survivors | Rejected two more. The cursor and both prefix searches passed |
| Independent run of the full suite on all ten | Same three passed. No passing client was filtered out |

Two collisions show where the fingerprint lacks detail. One candidate strips leading zeroes, so it treats `001` and `1` as equal. Another drops empty fields, so it accepts `A<TAB>A<TAB>` and returns a pair. Both gave the expected answers on all nine probes. The [audit](performance/fingerprint-audit.json) retains the first disagreement for each failing client.

Since the probes belong to the full suite, a deterministic client passing every case must pass the probes. The interesting measurement is how many failing clients we can discard early. Here the filter caught five of seven. It took 90 observations to build the index and 37,510 comparisons to verify the shortlist, versus 75,020 comparisons for the full audit. Building the index also required compiling and launching every client. These counts establish no elapsed-time saving.

```sh
python3 fingerprint.py             # Offline shortlist from the saved index
python3 fingerprint.py --verify    # Run 7,502 examples per survivor
python3 fingerprint.py --audit     # Run all ten clients, including rejections
python3 fingerprint.py --index     # Rebuild the observations on stdout
python3 -m unittest verify_fingerprint
```

The experiment uses local source variants. It leaves the ordinary recipe selector and its behavioural qualifications unchanged.

## Can the fingerprint learn from a failed shortlist?

Two clients matched the original fingerprint and failed verification. One treated `001` and `1` as equal. Another accepted a trailing empty field. [The extension](evolve.py) checks the previous audit against the saved index and full suite, then appends the two failing examples in suite order. Expected answers come from the suite. The failures tell us which questions to ask.

The ten unchanged source trees each reused nine answers and ran two more probes. Seven new clients ran all eleven. The [extended index](performance/evolved.json) took 97 new observations plus 90 cached ones. A clean rebuild made 187 observations and produced a byte-identical file. A source hash change forces all eleven observations for that client. Both approaches still build each client.

| Clients | Shortlisted by nine probes | Shortlisted by eleven | Passed all 7,502 examples |
| --- | ---: | ---: | ---: |
| Original ten | 5 | 3 | 3 |
| Seven new source variants | 5 | 3 | 2 |

The seven new variants include related mistakes, so this tests whether the examples transfer across implementations of this particular contract. The new probes exposed a cursor that strips leading zeroes and a client that trims trailing tabs. Every client that passed the suite survived both filters.

The [full audit](performance/evolved-audit.json) also gives a counterexample to the revised fingerprint. A client that removes **leading** tabs answers `unique` for `<TAB>B`. The first field is empty, so the answer should be `invalid`. Testing the trailing field alone missed that distinction. We left this case out of the eleven probes to keep the evaluation separate from training.

```sh
folder=$(mktemp -d)
python3 evolve.py --extend > "$folder/extended.json"
python3 evolve.py --clean > "$folder/clean.json"
diff "$folder/extended.json" "$folder/clean.json"
python3 evolve.py                 # Offline lookup using the saved extension
python3 evolve.py --audit > "$folder/audit.json"
python3 -m unittest verify_evolve
```

This is one learning step for independent input lines. It leaves the original index and normal recipe resolution untouched.

## Can one counterexample suggest a family of probes?

The last audit caught a client accepting `<TAB>B`. Our contract says an empty field anywhere invalidates the whole line, even when two other fields match. That rule lets us move the empty field and predict the answer. The single failure alone could never establish that rule.

[The experiment](probe_family.py) freezes four groups in a [plan](performance/family-plan.json) before exercising nine fresh source variants. Each group starts with the same eleven probes. The literal group appends the observed failure. The renamed group adds four more examples with different text after the leading tab. The positional group instead puts one empty field in every position among one or two copies of B.

| Group | Probes | Candidates retained | Faulty clients retained |
| --- | ---: | ---: | ---: |
| Original | 11 | 8 | 6 |
| Replay the failure | 12 | 7 | 5 |
| Vary the text | 16 | 7 | 5 |
| Move the empty field | 16 | 5 | 3 |

The original 7,502 examples had no interior empty field. We expanded the audit to 8,865 examples by enumerating up to five fields drawn from X, Y, a space and the empty string. The new alphabet tests whether the same mistakes occur on different inputs. The [recorded answers](performance/family-results.json) show that all groups retained both clients that passed this audit.

Consider a client that checks only the first and last fields. It correctly rejects every renamed example. Given `B<TAB><TAB>B`, it reports a duplicate at `0,2`. Moving the empty field exposes that error. The separate audit reproduced it with X.

Three faulty clients still matched the positional fingerprint. One skipped an interior field in longer lines, one rejected only a single empty field, and one treated a space as empty. These are deliberately related variants. This comparison tests a particular transformation of one known failure.

```sh
folder=$(mktemp -d)
python3 probe_family.py                         # Compare saved groups offline
python3 probe_family.py --run > "$folder/run.json"
diff performance/family-results.json "$folder/run.json"
python3 probe_family.py --examples > "$folder/cases.json"
python3 recheck.py jsonl --prior performance/mutation-checks.json --examples "$folder/cases.json" --check > "$folder/checks.json"
python3 -m unittest verify_probe_family
```

The existing record already covers the leading-field failure and invalid output. Adding the family runs four new cases on each of five affected components. It leaves the ordinary selector unchanged.

## Can we keep the fingerprint at sixteen probes?

Take the sixteen positional probes and add the three failures from the last audit. One line contains a single space. Another has two empty fields. The third has an empty field after a duplicate pair. Which three older probes can we afford to drop?

[The optimiser](budget_probes.py) collected all nineteen answers from [39 previous clients](performance/budget-replay.json). It tried all 969 subsets of size sixteen. Each had to preserve every pair of clients the original fingerprint distinguished, including different wrong answers. We included the expected answers as one more row. Of 55 feasible sets, we preferred those rejecting the most wrong clients, then distinguishing the most pairs, then making fewer changes and using shorter inputs.

The [frozen choice](performance/budget-plan.json) preserved all 691 original distinctions and matched the 724 available from all nineteen probes. It dropped `A<TAB>a` and the two lines with a duplicate pair followed by an empty field. The historical clients gave us other ways to tell those behaviours apart.

We then built [nine fresh clients](performance/budget-challenge.json), deliberately including special cases for the dropped probes. Every client also ran the 8,865-example audit. The table counts faulty clients that slipped through each filter.

| Filter | Earlier 39 | Fresh 9 |
| --- | ---: | ---: |
| Original 16 | 3 | 2 |
| Extended 19 | 0 | 0 |
| Replacement 16 | 0 | 2 |

The replacement caught the two fresh faults involving spaces and multiple empty fields. It missed a case-insensitive comparison used only for two-field inputs and a client that overlooked a final empty field after a match. Both had been caught by the original sixteen. Every filter retained all clients that passed the audit.

**What does the budget need to buy?** After the challenge we used all 48 clients to find the smallest subsets within these nineteen probes. Separating every failing client from the expected answers took 14. Preserving all observable differences between clients took 17. These are hindsight results for this pool. The challenge deliberately targets weaknesses, so the counts cannot estimate a general failure rate. The experiment leaves the active fingerprint unchanged.

```sh
python3 budget_probes.py                  # Offline comparison and hindsight minima
python3 -m unittest verify_budget_probes
folder=$(mktemp -d)
python3 budget_probes.py --replay > "$folder/replay.json"
diff performance/budget-replay.json "$folder/replay.json"
python3 budget_probes.py --freeze > "$folder/plan.json"
diff performance/budget-plan.json "$folder/plan.json"
python3 budget_probes.py --challenge > "$folder/challenge.json"
diff performance/budget-challenge.json "$folder/challenge.json"
```

Each stage checks the saved inputs from the preceding stage. The budget counts observations. Probe runtime and input length can vary substantially.
