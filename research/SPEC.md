# Which bit of code did the test exercise?

Living research spec · 16 December 2026 · Offline reuse spike complete

[Original question and frozen protocol](SPIKE-01.md) · [Results and counterexamples](RESULTS.md)

## What changed

We asked whether extracting setup, actions and assertions made useful source easier to find. Our version found a relevant implementation in the first three results once in eight attempts. Names plus assertions did it six times. Leave that baseline alone. The 49 tests from mostlylucid.packing at f8e9ffd still fit comfortably in exact search.

All five searches found the right rota test first. All five then showed the developer three constructors for setup. The useful code was further down the same test. In the array example the constructor itself was the interesting operation.

## Attribution experiment (completed)

Can we follow a value backwards from a check and give the developer the three declarations most worth reading? The developer needs a reason for each lead. A static relationship alone doesn't certify a behaviour.

**Proposed time limit** is one development day. Hold the name-plus-assertion rankings fixed. Keep the existing source order as the control. Trace the expression under the assertion to its producer, preserving constructors when they supply the value. Show the path from the assertion to each proposed symbol. Where the path is ambiguous or leaves supported syntax, say so and keep the old order.

Use the rota and arrays cases for development. Freeze fresh independently labelled examples before claiming an improvement. Include a constructor that really matters, a helper hiding the operation and an unrelated fixture called by most tests. Compare the same three-symbol budget and review lost hits. Reject a new rule that merely removes constructors or invents a relationship. If the improvement only holds on examples used to design the rule, record it as inconclusive.

No model changes, HNSW adoption or source assembly in this experiment. If the ranking problem persists, inspect the labels and source links before adding machinery.


## Review and next question

[Attribution tied at five hits each](SPIKE-02.md). Keep paths as explanations. Local identifier slots helped one implementation search overall while losing a test hit. Keep the original name channel too. [The web experiment](web/README.md) derived a Python predicate for a C# guard. I had to identify the counter, domain and meaning of rejection.

Can Plane distinguish a limit on the whole response from a limit on one chunk? Both can contain exactly the same comparison. A recipe asking for a cumulative limit needs the initialization, update and effect order. Start with the compiled reader and a control which resets the counter each iteration. Replay the same payload under several chunkings. Require a counterexample for the reset version and preserve unknown when the update can't be established. Keep this a local research spike.


## Review of the stream experiment

[The two counters](web/STATE.md) produced identical scalar comparisons and different state contracts. All 24 compiled/derived replay pairs agreed. The replaced counter admitted the oversized response for all three chunkings. Unknown updates stayed unclassified. Retain the state transition alongside the comparison.

The next question is who can see the output when the reader fails. The loopback adapter withheld a partially filled buffer. The generated reader alone would expose earlier chunks to any supplied sink. Try two compositions using the same reader, one writing directly and the other publishing only after success. Check the externally visible bytes after a late size rejection and a mid-stream read failure. Can a recipe distinguish those compositions without changing the identity of the shared reader?

## Publication check

The same generated reader produced six visible bytes on both successful paths. Direct output exposed three bytes after a read error and 10 MiB after a late rejection. Staging exposed zero in both cases. Attach that observation to the composition, with its sink and failure assumptions. The next open question is whether Plane can infer the publication boundary from the calling code instead of receiving a manually selected adapter.


## Publication boundary review

[The source analysis](web/PUBLICATION.md) found the private-buffer handoff in LucidRAG. The Python experiment selected two of eight callers, withheld judgement on dynamic lookup and exercised one assembled solution over loopback HTTP. A normal return carrying False and a thrown exception need separate obligations. Neither a byte limit nor a local buffer establishes both properties.

The reader's outcome summary was still supplied by hand. Can we derive that summary from the reader itself? Compare a reader that returns False on oversize with one that throws before publishing the offending chunk. Hold the adapters fixed, predict which compositions still qualify, and reject unsupported paths. Keep the distinction between a rejection and an interrupted read even if both use exceptions.


## Reader outcome review

[Three readers and eight callers](web/EFFECTS.md) showed why a composition needs both an output policy and a signal contract. Plane inferred the size-rejection and success signals from the Python loop. Interruption and sink behaviour remain assumptions. The simplest generated handler worked when the incoming stream could fail only with OSError. An iterator ValueError was misclassified as a size rejection. Keep that negative example even though the current recipe excludes it.

Can we recover the distinction at the point where the reader detects oversize? Try a dedicated rejection type or a tagged result. Hold the acceptance criteria fixed. Inject the same exception type from both the input and the size check, and require that an unrelated input error survives. Reject any candidate that relies on exception message text.


## Error origin review

[Rewriting the recognised size rejection](web/ORIGIN.md) preserved unrelated input errors. When the reader had to stay intact, observing the remaining budget worked within the recognised loop. Identifying iterator exceptions alone failed on an invalid chunk. Keep both counterexamples. All four local rewrites matched the earlier assembly after parsing. Prefer reusing that solution under the same recipe and recheck its obligations.

The next question is whether we can make this decision before generating the alternatives. Mix the earlier assembly with close but incompatible neighbours. Change one requirement at a time, including chunk size, publication policy and provenance constraints. Can Plane retrieve the simplest admissible assembly or report that none qualifies? Record which obligation removed each candidate.


## Offline lookup review

[Eight controlled lookups](web/REUSE.md) selected existing implementations or abstained. Widening the iterator error set removed the earlier bridge. The selected assembly stayed the same. The lookup needs the rejected alternatives as evidence that the requirement mattered.

The catalogue still trusts its own measurements. Can we invalidate just the obligations affected by a changed assumption? Change the checker, reader or sink independently and record which checks have to run again. Compare against a full rerun. Keep an unknown dependency conservative.

## Selective refresh review

[All 12 incremental comparisons](web/REFRESH.md) matched clean measurements. Adding a second prefix exposed a false positive in a deliberately faulty reader. Only the ValueError group needed rechecking. The original OSError-only recipe remained answerable throughout.

We chose that prefix because we knew the fault. Can Plane derive useful probes from the code or tests without seeing the faulty implementations? Freeze the probes first. Compare their ability to distinguish held-out readers against the current examples at the same execution budget. Retain a counterexample for each newly rejected candidate.

## Probe selection and missing C# review

[Five patterned probes](web/PROBES.md) exposed 20 of 22 controlled faults versus 17 with zeros. We retained the original fault positions because the alternative lost early interruption checks.

[Khloe](khloe/README.md) tested a missing C# implementation. Supplying a staging strategy moved one local model from 8/72 to 72/72. A deterministic emitter achieved the same result. Normalisation recovered the inclusive boundary under renaming and equivalent guard syntax. The maximum incoming chunk size stayed external.

Can we extract the staging strategy from a different existing implementation and supply it as a reusable decision about state? Keep the same independent probes. Require a changed publication policy to change the recovered contract or stop recognition.

## Transfer review

[Two adapters agreed on a strategy](khloe/README.md#can-plane-recover-the-staging-decision). The local model ignored the compact strategy but passed 72/72 with ordered steps. The loop template contributed algorithmic knowledge. Can we find other cases across the owner's repositories where tests and implementation suggest the same strategy? Index without executing projects and keep discovery separate from verification.

## Corpus discovery review

[Default-branch discovery](corpus/README.md) found five method candidates by title and read/write calls in the first snapshot. One matched the original reader grammar. A second family uses a caller-supplied limit, a 16 KiB buffer and an explicit break at EOF. Can we recover a symbolic limit and bind it at a call site? Keep the distinction between buffer capacity and the maximum accepted response. Reject a changed comparison or write order and retain unresolved callers.

## Caller binding review

[Three formerly unresolved readers](corpus/README.md#a-limit-belongs-to-a-call) share the same parameterised decision. Binding each call separately exposed two limits. A 2 MiB prefix and one more byte separate the Markdown caller from the image callers. The original 10 MiB recipe agrees with the latter on the size decision alone. The tests also reversed the requested limit, so neither policy is privileged.

Can we reuse the parameterised reader by specialising the limit from the recipe, independently of its original callers? Require evidence for how exceptions map to Boolean rejection, and establish whether a 16 KiB buffer can be narrowed without changing the publication policy. Keep dynamic call sites unresolved.

## Reader specialisation review

[The LucidView replay](khloe/STREAM.md) separated rebinding, signal translation and read width. Both projections and the source reader agreed with the oracle on 80 cases at 10 MiB. But read-ahead differed, and a scheduled fault on call 642 produced rejection at one width and interruption at the other.

Which facts about a source allow reuse across chunk sizes? Compare byte-position faults with call-count faults and explicitly model whether consumption is observable. A query missing these assumptions should still find the candidate, but should withhold the equivalence claim.

## Runtime evidence review

[Controlled faults](khloe/STREAM.md#generate-the-fault-from-observed-runs) separated call-dependent behaviour from aligned byte faults. The solver recovered the earlier witness and found another at a different split. [Two BenchmarkDotNet runs](khloe/perf/README.md) showed a repeatable 8 KiB allocation saving for a small response. All three readers allocated about 32 MiB to reject 10 MiB plus one byte.

Can we reduce allocations on rejection without losing all-or-nothing publication? Compare bounded staging strategies under the same fault probes. Include the cost of retained buffers as well as allocations per call.

## Compiled guard review

[DotNetProve checked the emitted IL](khloe/il/README.md) and replayed a boundary error and an overflow. The guard proof depends on the input contract. Removing the count bound makes the same compiled addition unsafe. The jagged-array publication check was skipped.

Can we verify the publication decision on a smaller state representation and separately demonstrate that the real adapter implements that transition? Preserve the distinction between the abstract state proof and the unresolved collection and iteration behaviour.

## Stopping point · Plane Fetch

[The batch fetch application](fetch/README.md) consumes generated code for bounded streaming, private staging and publication decisions. The loopback tests cover failure preservation and conditional refresh. A separate proof build checks four scalar obligations. The model comparison remains offline. [D3 4B](decision/README.md) was the strongest of three sizes on paired publication questions, including a consistent wrong answer. Keep execution and proof responsible for acceptance.

This establishes one working use of a recognised capability with a hand-written template and application glue. It does not establish automatic synthesis of a complete app from arbitrary indexed tests.

## Native client review

[Plane Fetch on .NET 11 NativeAOT](fetch/README.md#net-11-nativeaot) ran the same publication cases as both managed builds. The compiled artefact matters. Record its hash, target, runtime and observed behaviour separately from the IL proof. A small one-request client showed a lower process-to-result time on osx-arm64. The same generated source and fixture passed on [Windows x64](fetch/README.md#windows-x64), including a second live refresh with unchanged content. The Windows proof build passed all four IL checks. Neither run establishes native equivalence for arbitrary inputs.

## Can the budget change the solution?

[The native staging trial](fetch/trial/README.md) selects a measured executable from two generated widths. The allocation delta repeated. The speed ranking reversed. Next, interleave candidates on the same workloads and try short, asynchronous reads before using timing to rank them. Keep a failed contract disqualifying regardless of cost.

## Can we fill a missing guard?

[The variable-limit experiment](khloe/gap/README.md) recovered a reusable C# predicate from a hand-written requirement. Both 3B answers passed. Both smaller answers failed. Historical evidence did not improve either outcome. The accepted predicate also passed a NativeAOT client replay.

Next, hold the model and contract fixed. Compare a second attempt with no guidance against one given a single failing input from its own first attempt. Keep the independent oracle hidden. Check whether the repair generalises beyond that input and preserve any new counterexample.

## Does one counterexample repair a guard?

[Two matched retries](khloe/gap/README.md#can-the-smaller-model-repair-its-own-code) produced no acceptable model repair. One fixed the supplied input and regressed on the wider grid. A bounded search used the same witnesses and four further refutations to select a proved expression. The second historical witness eliminated no extra candidates.

Next, compare a solver's first witness with a witness chosen to separate the remaining candidates. Freeze the family and order. Count distinct candidates eliminated and solver calls to the first proved implementation. Repeat with both correct widened forms removed to check that selection can report exhaustion.

## Can a parent rely on two checked children?

[The composition spike](fetch/composition/README.md) adds explicit obligations for the reader's bounds, the release adapter and their joint decision. Three faulty callers passed every leaf check and failed at the parent. The next unresolved link is the staging summary itself. Can we extract it from the async reader and detect a wrong completion flag without hand-writing the assumption?

## Can the parent detect a false staging summary?

[The staging projection](fetch/composition/README.md#recover-the-reader-summary-from-source) reads completion flags and counter updates from one symbol-normalised loop shape. Three mutated readers passed the leaf proofs and release adapter checks. Each failed the reader contract and the combined decision. A false success flag produced the same partial file as a caller ignoring completion, with a different failed obligation.

Next, check whether the caller actually consumes the decision before replacing the target. A correct release predicate can still be bypassed. Treat an unrecognised control path as unknown.

## Does a correct decision actually control publication?

[Caller flow analysis](fetch/composition/README.md#does-the-caller-act-on-the-decision) separated deciding from acting. All three new faulty callers passed the decision subtree. Moving before the check even preserved the original statuses and exit codes, while overwriting both rejected targets. Keep file effects as independent evidence. A remaining assumption is that the file being moved contains the exact bytes whose digest was checked.

## Do the bytes survive publication?

[The content experiment](fetch/composition/README.md#are-the-published-bytes-the-ones-we-hashed) identified three faulty variants whose control flow and publication decision passed. In the same-length overwrite case the reported SHA-256 matched the manifest, while independently hashing the target found a different digest. Keep the distinction between the value a component reports and the effect observable by its consumer.

The next question is evidence reuse. Can a change confined to the move invalidate the enclosing content guarantee while retaining the independent reader evidence? Require an explicit dependency trail and compare incremental results against a clean verification run.

## How much evidence survives a change?

[Incremental replay](fetch/composition/README.md#how-much-evidence-survives-a-change) matched all 192 obligation statuses and all parent results across twelve variants. It reused 169 positive results. A staging overwrite changed one obligation, leaving the reader branch intact. This measures proof reuse within one session.

Next, test a change to an assumption with the implementation held fixed. Version the assumption, identify which parent guarantees depend on it and require an unknown result when the application can no longer establish it. Compare against a fresh run as before.

## Can a guarantee change while the code stays fixed?

[The file handoff spike](fetch/composition/README.md#what-if-the-file-changes-after-the-client-exits) held one assembly fixed. Requiring a later consumer read made immediate evidence insufficient. A second writer produced a counterexample. A new publication needed its own observations. Only the handoff and two dependent input requirements were reassessed, and each transition matched full verification.

Next, test whether a recipe can satisfy a stronger handoff requirement by selecting an implementation that verifies the bytes at consumption. Include a control that checks the path and then reopens it. Require the consumer to use the same bytes it checked.

## Can the consumer survive a failed path assumption?

[The recomposition experiment](fetch/composition/README.md#can-we-replace-a-failed-handoff) selected a verified snapshot before the delay for delivery and a verified snapshot at use when rejection was acceptable. Both reopen strategies consumed changed bytes in at least one trial. With a zero retention budget the delivery recipe had no solution among the four candidates. In the end-to-end replay the selected native consumer delivered the publisher's original bytes after the path changed.

The remaining gap is deriving the snapshot lifetime and identity from source. Can we tell whether verification and consumption observe the same array, including through an alias, without being told the strategy name?

## Can the source tell us which snapshot survived?

[The alias experiment](fetch/composition/README.md#was-the-array-that-passed-verification-still-intact) replaced hand-assigned retention with read origins and uses across the delay. Multiple aliases counted once. A one-bit write through an alias invalidated the checked content despite identical array identity. The selector requires both source evidence and runtime probes.

Next, test a defensive copy. Different array identities can preserve identical bytes. Can the analysis track which version was copied, then distinguish writes to the original from writes to the copy?

## Does a copy preserve a verified value?

[Defensive copy replay](fetch/composition/README.md#does-a-defensive-copy-preserve-verification) separated object identity from content version. Moving the same write across Clone changed both eligibility and the observed bytes. The selected native consumer returned the published value despite changes to the original array and the file. The analysis is conservative about independent reads and unrecognised transformations.

Next, compare full-buffer copies with slices. Can the analyser infer exactly which byte range the digest covers and whether the consumer receives that range in order?

## Does coverage imply the requested result?

[Range replay](fetch/composition/README.md#which-bytes-are-still-covered) separated provenance from the requested offset and order. A shift and a reversal kept checked bytes but failed the recipe. A write at index 11 invalidated [4,12), while a write at index 12 left that interval intact. The native consumer delivered eight bytes from the pinned document after its path was replaced.

Next, compare a copying array slice with a view over the original storage. Can a view meet the same integrity and retention budget when the backing array is still live?

## Can a read-only view carry an eight-byte retention budget?

[The backing array experiment](fetch/composition/README.md#what-does-an-eight-byte-view-retain) measured an eight-byte segment of a 10 MiB array and an independent eight-byte copy. The view exposed an in-range change made through another reference. The copy survived it. Only the copy met the eight-byte retention limit. Both read the entire document first.

Next, test a streaming implementation that hashes each chunk while copying only its overlap with the requested range. Require it to withhold output until the final digest matches. Change a byte far outside the requested interval and check that it refuses delivery.

## Can we verify a 10 MiB document with a small working buffer?

[Streaming replay](fetch/composition/README.md#can-we-verify-the-whole-document-while-keeping-eight-bytes) selected a 4 KiB streaming reader under a 64 KiB managed allocation budget. Both readers passed the behaviour checks. Only the streaming reader met the budget. Its NativeAOT build allocated 4,704 managed bytes per measured read and rejected a changed final byte outside the requested interval. The IL checks cover overlap, copy bounds and the release predicate.

Next, can the recipe generate those checks for a different interval? Request eight bytes spanning the 4 KiB boundary and compare the result with a whole-document reference under different read schedules.

## Can a recipe move the range and its verification together?

[Crossing replay](fetch/composition/README.md#what-if-the-requested-bytes-cross-a-buffer-boundary) generated both readers and four proof obligations for [4092,4100). All four proved for the specialised reader and all four were refuted against the old [4,12) implementation. Each build passed 23 runtime cases. The native streaming reader stayed within the allocation budget.

Next, keep the interval correct but alter the destination offset of a copy. Can we catch a byte-order error that preserves the count and stays inside the output array?

## Does a safe copy preserve order?

[The mirrored reader](fetch/composition/README.md#can-the-reader-put-the-right-bytes-in-the-wrong-order) passed intersection, bounds, progress and release checks. The new ByteOrder obligation refuted its destination mapping. Changing only read size produced the correct slice, swapped halves or a complete reversal. Both ordinary recipes passed all five checks.

Next, can we establish that the compiled copy actually uses the proved offsets? Keep the helpers correct and substitute a different expression at the call site.

## Does the compiled caller use the proved offset?

[Call-site replay](fetch/composition/README.md#does-the-caller-use-the-proved-result) kept the helper call but discarded its result. All five arithmetic checks passed. The managed caller differed from the reviewed IL and the output halves swapped on a 4 KiB read. The previous mirrored helper passed the caller comparison but failed ByteOrder. Plane now requires both checks for this streaming fixture.

Next, can we follow the offset through a temporary local and accept a harmless refactor while still rejecting a discarded or overwritten result?

## Can a harmless refactor retain eligibility?

[Local-variable replay](fetch/composition/README.md#can-a-verified-offset-travel-through-a-local) accepted the same copy expressions after a store and reload. Overwriting the offset with arithmetic that cancels the verified value kept all five helper proofs green but failed the caller check. The temporary passed all 23 managed cases.

Next, what happens when two branches assign the offset? Require every path reaching the copy to supply the verified value, including paths missed by the runtime fixtures.

## Can a bad branch survive every existing test?

[The branch experiment](fetch/composition/README.md#what-if-only-one-branch-changes-the-offset) accepted the equivalent two-arm caller and rejected a one-byte adjustment on a single path. Both passed all five helper proofs and all 23 existing runtime checks. After selection, a read width taken from the IL condition reproduced the discrepancy.

Next, can Plane distinguish an unreachable bad arm from a reachable one using the reader's size and overlap constraints? Keep unknown cases ineligible and produce a concrete read schedule for reachable differences.

## Which copy paths are possible?

[Reachability replay](fetch/composition/README.md#can-the-differing-branch-actually-run) checked the differing arms against the read and overlap constraints. Z3 ruled out size 4,097 and offset 4,100 for [4092,4100). Size 4,094 was feasible at offset zero and its replay produced the wrong bytes. Shifting both bounds one byte makes offset 4,100 feasible again.

Next, can we turn a model with a nonzero offset into a sequence of short reads and independently reproduce a defect that only occurs after the first chunk?

## What if a feasible read schedule gives the right answer?

[Multi-read replay](fetch/composition/README.md#what-if-the-first-reachable-example-works) reached offset 4,097 after reads of 4,096 and one byte. A one-byte third read returned the correct slice. Excluding that single model gave a two-byte third read that corrupted the output. The observed positions and lengths matched both schedules through EOF. The four-trial search budget applies only to generating examples.

Next, can we derive the condition for a different destination from the IL expressions and ask Z3 for a distinguishing read directly? Test against a harmless arithmetic rewrite where both destinations always agree.

## Can a reachable rewrite preserve the same destination?

[Expression comparison](fetch/composition/README.md#can-we-ask-for-the-first-read-that-changes-the-destination) asked Z3 for a different destination under the compiled branch guard. It accepted D + size - size for all modelled reads. For D + size - 1 it generated 4,096, 1, 2 on the first attempt. The observed slice was wrong. Both managed candidates passed the five helper obligations and 23 ordinary cases.

Next, compare the source index and copy length too. Can a reader deliver different bytes while preserving the destination, length, bounds and document digest?

## Can a verified chunk supply the wrong bytes?

[Three-argument replay](fetch/composition/README.md#which-copy-argument-changed) isolated differences in source index, destination index and copy length. The source shift delivered the wrong interval within the verified chunk. The short copy left a hole while the independent counter still reached eight. An equivalent guarded rewrite of all three expressions remained eligible.

Next, does the progress counter actually measure the bytes written? Derive a per-step obligation tying the increment to the copy length and test a caller whose copy is correct but whose accounting is wrong.

## Does the reported count track the copy?

[Counter replay](fetch/composition/README.md#did-the-counter-measure-the-copy) separated the required overlap from the bytes actually copied. A reader that staged eight correct bytes but counted seven withheld a valid result. A reader that copied seven and counted eight released a damaged result. Counting seven correctly still failed the requested length obligation.

Next, can Plane propagate the actual counter state across multiple reads and predict release when two wrong increments cancel in the final total?

## Can two bad updates cancel?

[Stateful replay](fetch/composition/README.md#can-two-wrong-increments-produce-the-right-answer) predicted the next counter from the previous reported value and the compiled expression. All 128 chosen schedules delivered the right result, but 32 violated the intermediate progress obligation. The diagnostic build agreed with all 576 predicted copy steps.

Next, can the recipe distinguish a final-output requirement from a per-step progress requirement and ask for the evidence appropriate to each?

## Which progress contract does the consumer need?

[Contract replay](fetch/composition/README.md#which-observations-does-the-caller-depend-on) selected finalise for final output and direct for accurate per-copy progress under a fixed experimental preference. Z3 found a missing prefix case in the previous sweep. Reading six bytes before a 4,094-byte read makes catchUp withhold a complete result. The check covers one through eight overlapping reads for this eight-byte recipe.

Next, can a parent recipe infer which progress guarantee it requires from how it consumes the child result?

## Which child guarantees reach the parent result?

[Parent projection replay](fetch/composition/README.md#can-the-parent-tell-us-which-contract-to-check) followed fields through compiled helper methods. Download discarded progress and selected finalise. History retained progress and selected direct. Forcing the same weaker reader into History preserved the payload but exposed incorrect counts. An unsupported transformation produced no selection.

Next, can a parent depend on progress indirectly through a decision while returning only the bytes? Compare a caller that drops the history with one that uses it to decide whether to publish.

## Can a child value affect the parent without being returned?

[Conditional parent replay](fetch/composition/README.md#can-progress-matter-when-the-parent-returns-only-bytes) followed a first-count comparison through compiled calls. SingleCopy needed perCopy because the comparison controlled delivery. EitherWay needed finalOutput because both arms returned the same bytes. The forced weaker reader delivered a correct slice on a schedule where SingleCopy should have withheld it.

Next, can the child establish just the predicate the parent relies on? Check whether the first reported count equals eight exactly when the first copy completed the slice, even if other counts are inaccurate.

## Does the parent need the whole count?

[First-completion replay](fetch/composition/README.md#how-much-progress-information-is-enough) separated the truth of the first completion decision from exact counts. The completionOnly reader qualified for SingleCopy while failing History. The bounded check still requires final delivery and rules out both premature and missed completion.

Next, can two parents sharing one child combine their requirements and invalidate the selection when one begins exposing a history?

## Can two parents share a reader?

[Shared selection replay](fetch/composition/README.md#can-two-parents-share-a-reader) rebuilt Report four ways alongside an unchanged SingleCopy. A redundant branch kept completionOnly eligible. Exposing the history required direct. Replaying the old selection gave the right bytes and the wrong progress. An unknown projection stopped selection. Evidence split across two readers could satisfy each parent separately while leaving no shared choice.

Next, can Plane establish a missing obligation by proving an implication between contracts for the same reader and assumptions? Try deriving firstComplete from perCopy and finding a counterexample in the reverse direction.

## Can one proof serve both parents?

[Contract implication](fetch/composition/README.md#can-one-proof-serve-both-parents) let SingleCopy reuse History's exact progress guarantee after removing the explicit firstComplete result. Z3 found a reverse counterexample that matched the saved completionOnly replay. A missing result can be derived within the same assumptions. An explicit disagreement still blocks selection.

Next, can we separate proof of the implication from the fixed eight-byte schedule and establish which assumptions make it hold for arbitrary slice lengths?

## Does contract reuse depend on the eight-byte fixture?

[Symbolic implication](fetch/composition/README.md#does-the-implication-depend-on-eight-bytes) established the forward rules for completed, contiguous reads of any positive integer slice length. The reverse implications fail for every length from two upwards in the abstract model. A one-byte slice collapses the distinction. The selector still requires implementation evidence within its original scope.

Next, can an inductive step over the reader's compiled counter update prove exact progress for arbitrary numbers of copies while respecting the actual counter width?

## Can the compiled progress update be checked inductively?

[Counter induction](fetch/composition/README.md#does-the-compiled-counter-stay-exact-after-every-read) proved the extracted direct update preserves exact coverage across any number of accepted reads within signed 32-bit bounds. Three alternative updates failed and had matching first-overlap discrepancies in a fresh fixture replay. A synthetic step beyond the signed limit demonstrated wraparound.

Next, can Plane infer the weaker invariant that completionOnly preserves and use it to justify a decision without demanding exact intermediate counts?

## Can Plane discover a weaker invariant?

[Predicate discovery](fetch/composition/README.md#can-plane-discover-a-weaker-invariant) started with one sample and closed the observed states under each compiled update. It recovered completionOnly's decision guarantee even from a run with no partial copy. All four classifications agreed with bounded checks and a fresh parent replay.

Next, can Plane derive the comparison vocabulary from the compiled consumer's branches and the reader's update instead of supplying it by hand?

## Can compiled consumers guide predicate generation?

[IL-derived comparisons](fetch/composition/README.md#can-the-consumer-supply-the-missing-comparison) recovered the four reader classifications by pairing values from a reviewed copy block and an observable consumer branch. A separately compiled reversal of the operands gave identical results. When the branch had no observable effect, dropping the payload length made the abstraction too coarse to establish completionOnly's guarantee.

Next, can a failed proof direct refinement? Start with only coverage and count, use a spurious early-completion state to request another comparison, and check whether the refined model still admits a real early report.

## Can a failed proof guide refinement?

[Counterexample-guided refinement](fetch/composition/README.md#which-comparison-should-plane-add-next) distinguished two spurious completionOnly failures from genuine early and missed completion. After adding the comparisons needed for the decision, Plane could discard its initial exact-count comparison and still prove the contract.

Next, can Plane retain the successful comparison set as a reusable proof strategy for another reader, while rechecking the new implementation and falling back to refinement when needed?

## Can the corpus retain how to prove a computation?

[Strategy transfer](fetch/composition/README.md#does-a-proof-strategy-transfer-to-another-reader) reused a predicate set on a separately compiled reader. The number of distinct sets checked fell from seven to three. Transferring the same strategy to direct raised it from one to four. Both runs checked the target IL and recovered the correct accounting guarantee.

Next, can the updater's dependence on the previous count predict when to skip retrieval? Test against fresh implementations and include the cost of choosing a strategy.

## Can previous-count dependence guide strategy choice?

[Three additional compiled readers](fetch/composition/README.md#can-the-counter-update-predict-which-proof-to-try) exposed a limitation. Both exact position reconstruction and reporting remaining bytes ignore the old count. Testing one symbolic step instead chose the cheaper starting point on all three, consuming 52 solver calls including routing against 106 cold. This measures query count only.

Next, can a successful step query serve as a checked proof obligation, avoiding duplicate solver work while preserving the base, exit and consumer checks?

## Can a prediction become evidence?

[Step-query reuse](fetch/composition/README.md#can-the-prediction-discharge-a-proof-obligation) reduced 52 solver calls to 46 by using direct induction where possible, then to 44 by reusing two identical preservation checks. The consumer and exit checks remain independent. The remaining-bytes implementation still required refinement.

Next, which obligations actually depend on the reader's implementation? Compare sharing identical base and exit questions within one composition against keeping all answers local to each reader.

## Which obligations depend on the reader?

[Composition-scoped sharing](fetch/composition/README.md#which-obligations-can-two-readers-share) reduced the three-reader comparison from 44 solver calls to 38. The second exact reader required one fresh preservation query. Reversing the reader order preserved the total. The remaining-bytes reader still needed 30 calls for routing and refinement.

Next, can the refinement path separate common predicate questions from implementation-specific transitions? Compare two readers that both need the weaker completion invariant, with a faulty reader as a control.

## Can refinement share implementation-independent questions?

[Shared refinement](fetch/composition/README.md#can-different-counters-share-a-weaker-invariant) reduced the two weaker readers and an early-completion control from 74 to 48 solver calls. The second valid reader needed five fresh queries, all containing its compiled counter update. The control still failed when run first or last.

Next, can equivalent relations with different predicate orderings share a canonical representation? Check that normalisation preserves distinctions between early and late completion.

## Can different predicate layouts share verification evidence?

[Predicate normalisation](fetch/composition/README.md#can-equivalent-predicate-layouts-share-evidence) restored 22 lost cache hits when equality operands and predicate order changed. Across four readers the search returned from 83 to 61 solver calls. Z3 checked 384 layout and assignment combinations. Early and late completion remained distinct.

Next, can Plane recognise equivalent relations when one vocabulary adds a redundant equality? Compare two and three predicates, keeping the counterexamples separate.

## When does an extra equality add information?

[Equality-pattern normalisation](fetch/composition/README.md#when-does-an-extra-equality-add-information) gave the two- and three-predicate completion relations the same representation. The five-reader comparison dropped from 74 to 69 solver calls, preserving exact history and the early and late counterexamples. Z3 checked all 316 truth tables in this grammar.

Next, can a consumer query the corpus by the weakest guarantee it needs and retrieve stronger compatible relations? Test inclusion over these 32 classes against the existing contract checks.

## Can consumers retrieve stronger compatible implementations?

[Capability retrieval](fetch/composition/README.md#can-the-consumer-retrieve-stronger-guarantees) grouped eight readers into four classes using the inductive relations. The compiled consumers retrieved seven, six and three candidates for progressively stricter guarantees. The results matched the independent bounded checks. No solver calls were needed after indexing.

Next, can a reader satisfy the first-copy decision while violating the stronger all-step invariant? Construct a later false completion, then test whether separating the first observation from later progress recovers a missed candidate.

## Can a consumer observe only part of a history?

[First-observation retrieval](fetch/composition/README.md#does-it-matter-when-the-consumer-looks) reproduced a false exclusion. Two readers shared the same overall relation, but only one could report completion early on the first copy. Separating the first observation recovered the ninth reader for SingleCopy while excluding it from History and the combined request.

Next, can the compiled consumer tell us which observation to index? Compare consumers of the first, last and second samples, including histories too short to contain a second sample.

## Can compiled callers tell us which sample matters?

[Observation extraction](fetch/composition/README.md#can-we-tell-which-sample-a-caller-uses) recognised first, guarded second and last accesses. Seven implementations satisfy each of the first two callers separately, but only six satisfy both. A single-sample history caused the guarded caller to withhold the result, and an unguarded second access stayed unresolved.

Next, can a recipe distinguish two callers that both inspect the second sample but make different decisions when it is missing?

## What if there is no second sample?

[The missing-sample experiment](fetch/composition/README.md#what-if-the-second-sample-never-arrives) selected different compiled callers for withhold and useFirst. Both accept the same seven readers. The caller's own behaviour is part of the recipe.

Next, can we characterise a computation before we know which decision a caller will require?

## Can we index both answers before a customer chooses a rule?

[Interval search](intervals/index.py) asks Z3 whether each of four one-dimensional models can return true and whether it can return false for a gap, contact and positive overlap. [Saved answers](intervals/rows.json) distinguish a directional mistake that passes the original three cube examples. The models are hand translations. No code extraction is implied.

Next, can we keep that distinction when extracting the comparisons from source automatically?

## Does extraction preserve the search result?

[The three-axis spike](intervals/README.md) recovered all four earlier rows from the packing predicate and controlled C# variants. An unsupported narrowing edit stayed unknown. A compiled replay exposed a disagreement on identical unit cubes at the largest signed 32-bit X coordinate.

Next, can a solver supply a concrete distinguishing placement for a mixed row and replay it against the compiled predicate without a preselected grid?

## Can the implementations supply their own questions?

[Pairwise discovery](intervals/README.md#can-the-candidates-supply-the-questions) derived two distinguishing inputs from four supported predicates using only integer input bounds. Compiled replay confirmed the predictions. A new Y-axis edit agreed with the original on both inputs. Rebuilding with that edit produced a third question which separated them. Saved answers are useful retrieval filters scoped to a report.

Next, can we reuse the existing questions when adding a candidate, checking only unresolved neighbours and carrying previous answers forward by input identity?

## Can we extend the behavioural index?

[Incremental discovery](intervals/README.md#can-we-extend-the-index-without-asking-everything-again) reproduced the full report for five supported models with one new pair comparison instead of four. Eight existing cells carried forward. A caller's answers follow the input values, leaving the new question open. Full compiled replay remains in place.

Next, can we invalidate only the affected evidence when an existing predicate changes, including a previous equivalence that no longer holds?

## Can a change invalidate a proof while passing every saved example?

[Selective refresh](intervals/README.md#what-survives-a-change-to-an-existing-predicate) changed a Z comparison. All three old examples agreed, but the predicate fingerprint changed. Rechecking its prior equivalence produced a new distinguishing input. Twelve saved answers survived. A fresh build omitted one existing caller question, so the experiment also supports retaining required inputs independently of proof reuse.

Next, can an application recipe supply those required inputs and expected answers directly from an executable test?

## What can the recipe recover from an executable test?

[The packing test probe](intervals/README.md#what-does-a-real-test-require-of-the-predicate) recovered four calls and six permitted joint answers from the first assertion. Recording only the original 1001 trace would have invented requirements. Even the complete test passed with an inverted predicate. Its final check reused the same calculation. An independent check on the two selected origins eliminated that candidate. We still choose the test, assertion boundary and observation site by hand.

Next, can we identify which additional observation would distinguish the remaining candidates, and show a caller where the test is silent?

## Can the index identify a missing test case?

[Follow-up selection](intervals/README.md#which-question-would-narrow-the-search) found an existing Y contact example that separates the three remaining candidates. No new solver work was needed. Either explicit caller answer can become an xUnit fact. Compiled replay confirmed both alternatives across all three candidates. A single remaining candidate can still be wrong outside the observed inputs.

Next, can we turn the caller's general rule into the acceptance criterion and report when every remaining candidate fails it?

## Can we tell an unsatisfied contract from contradictory requirements?

[Contract acceptance](intervals/README.md#does-the-last-candidate-actually-meet-the-contract) checked three explicit alternatives. Positive shared volume admitted two predicates. Counting every contact contradicted the test's required conflict count. Counting Y-face contact in either direction agreed with that count but refuted every supported survivor. The single candidate left by the earlier example failed on swapped inputs. An out-of-catalogue control satisfied the predicate.

Next, can Plane propose a minimal source change for the missing capability, then establish its obligations against the contract and the complete application test before admitting it?

## Does the next request need a generator?

[Khloe's single-edit experiment](intervals/README.md#can-khloe-fill-that-gap-once) found a candidate on proposal sixteen, recovered its model, verified the Y-face contract and ran the packing suite in a temporary checkout. The next identical query retrieved the saved source without launching any tools. This covers one expression in its pinned host.

Next, can a different recipe reuse this implementation when its assumptions fall within the evidence, without requiring the same recipe digest?

## Can a different recipe consume the packing guarantee?

[The salon client](intervals/README.md#can-a-salon-reuse-the-packing-result) reused the stored expression and checked the new caller's projection against the earlier contract. Adjacent technician IDs produced a false collision. Spacing them two units apart worked for IDs up to 1023 but overflowed for unrestricted non-negative Int32 IDs. Both failures replayed. The accepted client passed 11,670 compiled comparisons and ran independently.

Next, can we derive the projection from the two contracts instead of supplying the axes and candidate spacings by hand?

## Can the contract choose the adapter?

[Counterexample-guided projection search](intervals/README.md#can-plane-derive-the-appointment-mapping) chooses an axis permutation and positive spacing. Holding Y constant and assigning technician IDs to Z removed the previous overflow while preserving the packing expression. The derived client worked for the largest non-negative Int32 IDs. The same search recovered spacing two when forced to use the old axes on the smaller domain.

Next, can we eliminate the record allocations and redundant constant-axis comparisons in the emitted client while independently checking that specialisation preserves the recipe?

## Can specialisation remove the representation we used to find a solution?

[Scalar specialisation](intervals/README.md#can-the-packing-machinery-disappear) recovered a three-comparison appointment predicate from the projected packing calculation. The emitted client needs no packing records. DotNetProve proved the compiled decision under valid inputs and replayed a refutation for an inclusive boundary edit. On this workload measured allocation fell from 192 to zero bytes per call.

Next, can the catalogue retrieve this scalar implementation directly for another compatible schedule, retaining its derivation and the bounds that made the arithmetic valid?

## What happens when the units change?

[Room reservation lookup](intervals/README.md#can-a-different-schedule-retrieve-the-scalar-directly) reused the exact scalar for a seven-day schedule in quarter-hour slots without invoking a solver during retrieval. The new caller agreed with the existing Period implementation on 213,444 booking pairs. Five-minute slots exceeded the earlier evidence, so that request returned no source.

Next, can a pair-relative origin recover finer-grained schedules without discarding valid overlaps or pretending that the existing arithmetic proof covers a longer window?

## Can we reuse an implementation by preserving only what the decision needs?

[Endpoint ranking](intervals/README.md#can-five-minute-bookings-reuse-the-same-source) maps four endpoints into 0 through 3. That lets the same source decide overlaps across a 2,016-slot week. DotNetProve verified the integer composition and refuted a tie-handling edit that satisfied the original bounds. The timestamp caller matched the reference on 213,444 pairs.

Next, can Plane identify when this handwritten mapping loses information? Ask for a minimum turnaround time and find two pairs with identical ranks that require different decisions.

## Did we lose information or choose the wrong decision?

[Room turnaround](intervals/README.md#does-ranking-keep-enough-information-for-room-turnaround) separates two reasons to reject a candidate. For a one-slot gap, endpoint ranks suffice but the overlap predicate gives the wrong answer on ties. For two slots, DotNetProve replayed two schedules with identical ranks and opposite decisions. A supplied adapter extends the ends before ranking and reuses the original scalar.

Next, can the search derive which endpoints to shift and by how much from the requested contract and counterexamples?

## Can the examples tell us which endpoints to move?

[Counterexample-guided turnaround](intervals/README.md#can-plane-derive-the-turnaround-adapter) recovered the ten-minute adapter in two corrections. The search chooses four outward shifts and the compiled verifier checks the emitted decision independently. A week-long gap produced a smaller shift than requested because the two thresholds are indistinguishable within one week.

Next, can we find the smallest change to the caller's window that invalidates a previously verified adapter and give the caller a concrete reason to recheck it?

## When does a caller outgrow the proof?

[Window expansion](intervals/README.md#how-far-can-we-widen-the-scheduling-window) found that five extra minutes invalidate the weekly adapter for a seven-day turnaround. Plane proved the preceding bound, replayed the first failure and derived a replacement. A ten-minute turnaround survived expansion to 365 days with the original shifts and a fresh proof.

Next, can a catalogue use these verified ranges to select among existing adapters before spending time on another search?

## Can the second caller skip synthesis?

[Range lookup](intervals/README.md#can-a-second-caller-skip-the-search) retrieved the repaired weekly adapter at 2,017 slots and declined the same request at 2,018. A ten-minute rule verified for a year served a shorter caller with the caller's own date limits. After learning a fifteen-minute rule once, a second request reused its source with external processes disabled.

Next, when a caller outgrows a saved range, can we try verifying the existing source on the wider domain before generating another implementation?

## Can an existing implementation survive a wider contract?

[Reverification](intervals/README.md#can-we-widen-the-proof-before-generating-code) extended the repaired weekly adapter to 2,018 slots without calling the shift search. When only the original adapter was available, the compiled refutation supplied a booking pair and the search recovered the repair.

## Can two prompts lead to the same reusable recipe?

[Prompt to recipe](intervals/README.md#from-a-prompt-to-a-recipe) normalised one week and seven days to the same window. The first fifteen-minute request reused the ranked overlap recipe, generated the missing adjustment and checked the assembled integer decision. The paraphrase retrieved byte-identical client files offline. The parser accepts controlled English and the resolver has one recursive decomposition rule.

Next, can a second parent reuse that whole fifteen-minute recipe as a child? Try checking a list of bookings and returning the first conflicting pair. Define which pair comes first before generating the traversal, and test a list whose only conflict is between non-adjacent entries.

## Can the pair decision become a child of a list search?

[First conflicting pair](intervals/README.md#can-a-complete-recipe-become-a-child) reused the fifteen-minute recipe and changed only the console entry point. Two counterexamples rejected neighbour-only and second-index-first traversal. The selected parent passed 4,692 comparisons and could be retrieved offline with its child evidence intact. Its evidence remains bounded testing.

Next, can we verify the traversal separately from the pair decision? Given an arbitrary predicate on pairs, establish that the loop visits every valid pair once in the required order unless it stops on a match.

## Which part of the list search can be proved independently?

[Pair traversal](intervals/README.md#can-we-check-the-traversal-independently-of-the-booking-rule) now has five compiled transition checks independent of the callback. Progress alone accepted a change that skips pairs on lists of six or more. The no-skip obligation refuted it and the prover replayed the failure. The driver passed all 1,100 answer patterns for zero to five items. The list recipe retains separate references to the cursor evidence and the child decision proof.

Next, can another list recipe retrieve this cursor unchanged for a different predicate and preserve the same proof identity? A duplicate-reference search would exercise the boundary without involving time or room IDs.

## Can two unrelated applications share the same verified computation?

[Duplicate reference search](intervals/README.md#can-another-domain-use-the-same-cursor) reused the booking cursor byte for byte with the same proof identity. Starting with an empty pair catalogue, the new parent rejected case folding and trimming and passed 3,913 comparisons with an independent grouping oracle. Its own evidence remains testing. No booking implementation appears in its emitted source tree.

Next, can a performance requirement change which recipe wins? Compare the pair cursor with a dictionary that preserves the smallest first index. Use `A, B, B, A` to reject an early return on the first repeated value, then measure time and allocation across duplicate positions and list sizes.

## Does a cost constraint change the retrieved implementation?

[Budgeted duplicate search](intervals/README.md#can-a-budget-change-the-source-plane-chooses) rejected the first-repeat shortcut and tested the corrected dictionary and cursor against the same 3,913 examples. For 1,024 references the recorded dictionary met a 100 µs and 32 KiB budget. The cursor met a 5 ms and 128-byte budget. Neither met 100 µs and 128 bytes together. Cost selection is confined to measured sizes and workload shapes.

Next, can the recipe express which workloads matter? With a duplicate in the first two positions the cursor finishes first at every measured size. Test whether the selected implementation changes when the caller supplies a realistic mix of early, late and unique imports.

## Can a workload reverse the ranking?

[Mixed imports](intervals/README.md#can-one-unusual-import-change-the-choice) challenged the weighted estimate with seven shuffled batches. Six predictions matched the faster candidate. With 128 references and 996 immediate duplicates in 1,000 imports, the cursor won twice despite the dictionary's lower estimate. Exact batch evidence now takes precedence for ranking. Both hard budgets still apply before selection.

Next, can we combine the two implementations? Check a short prefix of pairs in lexicographic order, then fall back to the dictionary. Keep the validation and first-pair obligations and measure whether that extra work buys anything on the same seven workloads.

## Does a hybrid improve the duplicate search?

[Prefix experiments](intervals/README.md#can-we-combine-the-searches) generated three short first-row scans ahead of the dictionary. A search over the first three items failed on A, B, B, A. The three pair prefixes and two baselines each passed 4,144 comparisons. Hybrids won all seven synthetic mixes, but moving the first match to (0,17) let the cursor beat all three. The extra speed depends on where the duplicate appears.

Next, can Plane derive a useful cutover from observed first-match positions? Choose a width on one sample and evaluate it on a held-out sample, including unique lists and pairs outside the first row.

## Can a trained shortcut survive fresh imports?

[Cutover training](intervals/README.md#can-plane-learn-where-to-switch) chose nine checks on a synthetic distribution whose first-row matches were limited to positions 1 through 9. The frozen client took 371 ns per import on held-out data against 583 ns for the dictionary. Moving all duplicates away from the first row reversed the result, 1,333 ns against 1,253 ns. These are local medians. The selected source passed 4,144 behavioural comparisons before evaluation.

Next, can Plane recognise when the training assumptions stop applying? Test whether observed shortcut hits and fallback costs justify switching back to the dictionary on a changing stream. Keep future outcomes hidden until after each decision.

## Can the last decision tell us enough to make the next one?

[Adaptive search](intervals/README.md#can-plane-notice-a-change-without-trying-both-implementations) counted shortcut opportunities from completed results, including while using the dictionary. It responded to a sustained change after 41 imports and to recovery after 24. The frozen and adaptive timings were close on long phases. On a stream alternating every 32 imports, adaptation lost to both fixed strategies in every run. Keep the policy experimental.

Next, can a policy identify when the previous block has stopped predicting the next one? Compare the cost of switching against staying with the frozen implementation, using new streams and recording prediction errors before any adjustment.

## Can Plane stop acting on bad predictions?

[Guarded search](intervals/README.md#when-should-plane-stop-trusting-the-previous-block) continued scoring forecasts while temporarily using the frozen shortcut. On fresh alternating inputs it cut switches from 46 to 2 and reduced median time from 1,026 to 974 ns per import. After the workload settled, resuming took three blocks. Ordinary adaptation had the better recovery median. These synthetic results leave the default selector unchanged.

Next, how much does the fallback matter? Hold the pause rule fixed and compare frozen prefix and dictionary fallbacks on streams that settle into opposite workloads.

## Does averaging two blocks improve the fallback?

[Fallback selection](intervals/README.md#which-search-should-run-while-forecasts-are-unreliable) used the preceding 64 completed imports to choose a search during a pause. It tracked a change in the mix, but won only two of six synthetic streams by median time. Two clients making identical search choices differed by up to 56 ns per import in the two matching cases. These timings give insufficient evidence to adopt pooling.

Next, can we isolate the cost of the choices? Replay recorded decisions through one compiled search loop, include identical traces under different labels to estimate timing variation, and measure the cost of making the decisions separately.

## How much time goes into deciding?

[Replaying saved choices](intervals/README.md#how-expensive-is-choosing-a-search) through one search loop put the cost of executing those plans between 839 and 1,319 ns per import across the workload medians. Scoring known results separately took 1.61 to 1.93 ns. On frequent-low, identical traces differed by 0.477 ns in the aggregate and 210.655 ns in one run. Keep individual runs alongside medians. The experiment leaves the recipe selector unchanged.

Next, can Plane recognise an inconclusive comparison? Record paired timings per round and test whether a decision rule can abstain on identical plans while still distinguishing materially different workloads.

## Can Plane decline to rank implementations?

[Paired replay](intervals/README.md#when-should-plane-decline-to-choose) required a repeatable 3% saving and checked identical plans for noise. It declined to rank the fallback policies on all six workloads. On frequent-high the fixed prefix cleared the speed rule against the dictionary, but identical plans had a 4.47% median gap in one run. A subsequent positive control with 30 early duplicates per block of 32 favoured the fixed prefix in 45 of 45 rounds under the same rule.

Next, can a recipe carry a performance preference scoped to its workload and environment? Test that a changed workload, missing evidence or inconclusive timing leaves all behaviourally qualified candidates available.

## Can a recipe carry a scoped performance preference?

[Scoped selection](intervals/README.md#can-a-recipe-reuse-a-timing-result) qualifies two duplicate-search clients independently of their timing records. The early fixture prefers the nine-check prefix. Changing the declared workload or execution target removes the preference while retaining both candidates. An invalid behavioural record blocks emission. This is opt-in and matches exact synthetic workloads only.

Next, can a parent recipe reuse a child's behavioural evidence while requiring fresh performance measurements for the composition? A fast search might make little difference once parsing and formatting are included.

## Can a parent use its child's evidence without inheriting its timing preference?

[Import composition](intervals/README.md#does-the-fastest-search-make-the-fastest-import) binds a tested search to parsing and formatting, then independently checks both assembled clients. The search-only result preferred the prefix on early duplicates. The parent saw 45 qualifying rounds but also a 3.30% median difference between identical calls in one run, triggering the existing noise veto. Neither workload justified changing the default. Missing parent timing evidence leaves both qualified choices available.

Next, can we localise rechecking after an edit? Change the required output format, keep search and parsing fixed, and test which checks can be reused and which composition evidence must be rebuilt.

## Can we recheck only what changed?

[Selective reverification](intervals/README.md#what-needs-checking-when-only-the-output-changes) establishes a separate parser check, then changes compact text to JSON Lines. The existing parser and search evidence carried over. The formatter required 194 checks and each of its two callers required 4,144. An unchanged second request reused every check. Neither split client inherited the previous import timings.

Next, can a change to just one search implementation leave its sibling's evidence intact? The two searches still share a qualification digest, so a single change can currently invalidate both.

## Can an unchanged sibling keep its qualification?

[Independent search evidence](intervals/README.md#does-a-change-to-one-search-affect-its-sibling) lets the dictionary client keep its qualification when only prefix equality changes. The checker reran 8,288 comparisons for that revision and 16,576 when both clients' shared dictionary changed. A reversed pair failed the prefix check before composition. A pending sibling cannot prevent offline emission of an unchanged, qualified client.

Next, can we localise changes to the examples themselves? Add a new counterexample and check whether existing evidence for unchanged examples can be retained without missing a regression.

## Can new counterexamples extend existing evidence?

[Incremental example checks](intervals/README.md#what-happens-when-someone-finds-a-missing-test) exposed a three-character key truncation that passed the original import suite. For unchanged correct clients, six new comparisons produced the same record as 20,920 comparisons from scratch. This result assumes independent lines and does not measure elapsed speedup.

Next, can a new example also reveal a blind spot before we introduce a defect? Compare the distinguishing power of generated inputs against small, controlled changes in reference equality and pair ordering.

## Which behaviours can the tests distinguish?

[Mutation testing](intervals/README.md#which-faults-can-the-examples-actually-detect) found four of 11 deliberate faults still passed the existing import and invoice tests. Three generated inputs exposed all four. They added 16 comparisons and produced the same evidence as a full run of 20,936. The allocation control remained indistinguishable on the tested inputs. This measures sensitivity to the selected changes only.

Next, can the distinguishing examples help retrieval? Query candidates with the small probe set before replaying the full contract. Measure how many incorrect candidates survive and whether the filter discards a valid alternative.

## Can distinguishing examples reduce the retrieval shortlist?

[Nine frozen probes](intervals/README.md#can-nine-examples-shortlist-a-search-implementation) rejected five of seven failing clients across ten held-out source variants. The five survivors included two that mishandled leading zeroes or empty fields. Full verification found both, leaving the same three passing sources as the independent audit. This counts comparisons only. The experiment still builds each client at index time.

Next, can the index learn from collisions without repeating every observation? Add the two missed examples, reuse the other nine answers for unchanged sources and evaluate the extended fingerprint on fresh candidates.

## Can retrieval learn from verification failures?

[Extending the fingerprint](intervals/README.md#can-the-fingerprint-learn-from-a-failed-shortlist) reused 90 answers across ten unchanged clients. Adding two probes and seven clients took 97 new observations. All 187 answers matched a clean rebuild. The new probes cut the fresh shortlist from five to three and kept both passing clients. One candidate still mishandled leading empty fields.

Next, can a single counterexample suggest a family of probes? Compare moving an empty field to different positions with simply replaying the observed failure. Keep a fresh set of implementations out of probe selection.

## Does varying the position of a failure help?

[Empty-field probes](intervals/README.md#can-one-counterexample-suggest-a-family-of-probes) use the contract to move an empty field around a known input. At equal probe counts the positional group exposed two more faulty clients than the renamed group. Both retained the two clients that passed 8,865 audit examples. Three faults remained, involving length, multiple empty fields and whitespace.

Next, can we use the surviving disagreements to select a small set of probes under a fixed budget? Compare adding more examples to replacing redundant ones, then check for regressions on earlier candidates.

## Which distinctions should a fixed budget preserve?

[Exhaustive replacement](intervals/README.md#can-we-keep-the-fingerprint-at-sixteen-probes) preserved every historical distinction with sixteen probes. On nine deliberately challenging new clients the replacement caught two previously missed faults and lost two old checks. After seeing all 48 clients, the minimum within this pool was 14 probes to separate faulty clients from the expected answers and 17 to preserve every observed pairwise distinction. Keep the original index unchanged.

Next, can we protect explicit contract boundaries while optimising the remaining budget? Compare a few required examples for case sensitivity, exact text and invalid fields with a selection based only on prior client answers.
