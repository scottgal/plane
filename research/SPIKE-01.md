# Can tests tell us what software does?

Living research spec · 16 December 2026 · Pilot complete, next experiment proposed

## The decision

Is it worth extracting behaviour from tests to make a Clean Tree recipe find implementations? Spend up to two development days on the next spike. A negative answer, or a clear demonstration that we cannot yet measure it fairly, ends the spike. This is research. No delivery estimate for an assembler follows from it.

**Who would use the answer?** A developer who can describe a required behaviour but doesn't know its name in the corpus. They will inspect at most three leads. Each lead needs a source location, a relevant example and the limits of the evidence.

## What we know

[The pilot](README.md) links all 49 packing tests to at least one production declaration. It measures test ranks. It does not measure whether a recipe can retrieve a suitable implementation. Our hand-written properties share an author with the queries. Keep all eight as development examples only.

Two observations have already changed the plan.

* Constructors count. Following ordinary method calls alone missed the array example entirely.
* Assertions omit actions. Adding raw assertions moved the array test from 15 to 21. We have yet to establish that retaining the edits helps. The whole test is a cheaper alternative worth trying.

## Next experiment

**Hypothesis.** On unfamiliar requests, a short automatically extracted account of the setup, action and observation will put a relevant implementation in the first three more often than the best simple baseline. A related result with an incompatible contract is still a wrong answer.

### Agree the exercise before changing the extractor

1. A request writer with access to domain scenarios but no test identifiers or pilot prompts drafts twelve new requests. Aim for eight answerable cases across at least three previously unused behaviour families, two reversed policies and two cases with no supporting implementation. The labels determine which are answerable. Avoid repackaging pilot queries.
2. A separate reviewer inspects the pinned packing source and records acceptable production symbols, supporting tests, conflicting rules and unknowns. Resolve ambiguous requirements before scoring. If we cannot get independent judgements, label the run exploratory. Preserve the unresolved questions.
3. Freeze the prompts, judgements, corpus revision and scoring rules before running the comparison. Keep held-out examples away from the extraction work. Record disagreements. A newly discovered valid answer is a spec bug. Revise the labels openly and rescore every method.

### One small implementation

Run `sh experiment.sh ../mostlylucid.packing` first. Use the existing Roslyn compilation in Program.cs. Start with ProblemCopiesAndCombinesDemands. Trace local array initialisers, constructor arguments, subsequent element writes and the asserted reads. Retain file, line range and revision for each observation. Emit one plain sentence per supported observation.

> After construction the caller changed the first demand to 100. The test still expected three combined units.

Keep the corresponding utility observation separate. Reject a description claiming arbitrary deep immutability. Mark unsupported aliases, branches or helper effects unknown. Fall back to the original text and count the fallback. No hand-written answers in the new retrieval arm.

Run the same extractor across the 49 tests. Embed each observation separately. For every arm rank test records before following the same production links. Take the best rank per test, then emit distinct production symbols in rank order, direct before second-hop, preserving source order within a hop. Take only the first three symbols. Show all intermediate ranks so a good test with a poor symbol link can be diagnosed.

### Compare like with like

Keep the existing lexical ranking as control. Use the same local model digest, query prefix, document prefix, exact cosine search and source revision for split names, names plus assertions, full test text and extracted observations. Log truncation or embedding failures. Never silently drop a request. Keep names as the fallback when no observation can be extracted. Break score ties by fully qualified test name.

For each answerable request record a hit if any of the first three distinct symbols is on the agreed list. Report paired gains and losses, first relevant rank, test rank, fallbacks, elapsed indexing time and query time. Count unsupported requests separately. Report every false acceptance. Similarity only proposes leads.

**Independent control.** Use the three cube offsets 0, 1 and 2. Strict overlap gives yes/no/no. Inclusive contact gives yes/yes/no. Reverse the required rule and withhold the middle result in separate runs. A conflicting or missing observation must never qualify for a mandatory rule. Keep the policy explicit. The current probe supplies it by hand. Retain Z3's counterexample and the C# mutant failure as separate evidence. Neither establishes the extractor is truthful.

### Review at the time limit

| Observation | Decision |
|---|---|
| More top-three hits than every baseline and no false acceptance or invented guarantee | Attempt independent replication on StyloFlow, with LucidRAG reserved for a later check. |
| Tie or loss | Keep the simplest equally good representation. Inspect the misses before proposing more work. |
| Correct test, wrong production symbol | Investigate attribution before changing the embedding model. |
| Unsupported guarantee or a contradiction accepted | Stop acceptance experiments. Preserve the counterexample and revise the evidence rule. |
| Insufficient independent examples or incomplete run | Report inconclusive with the missing evidence. No automatic extension. |

A single win warrants another experiment at most. It cannot demonstrate general validity. Keep the raw rankings and a short account of what changed in this file. No vector service, training, general proof translator, package extraction or UI in this spike.

## Questions for review

Can one observation be reliably attributed to a helper rather than its caller? How much setup is needed to preserve the meaning of an assertion? When do executable examples discriminate better than prose alone?

At review, record the date, revision, counterexample, decision and the next unanswered question. Retain rejected alternatives so a fresh session inherits the reason for stopping.
