# Can two correct components publish the wrong file?

Yes. In the [recorded experiment](observed.json) the caller ignored a single Boolean. The size guard rejected an oversized download. The release predicate correctly evaluated the arguments it received. The client still replaced a good file with a partial download.

This is a small application of [assume-guarantee reasoning](https://ntrs.nasa.gov/api/citations/20220009652/downloads/CoCoSIm_tutorial.pdf#page=11). Each child supplies a guarantee under specified assumptions. The parent must establish those assumptions, verify the connections and show that the guarantees imply its own requirement.

## What gets checked?

* The four [existing leaf proofs](../Proof.cs.txt) cover the bounded addition decision and the publication predicate.
* ReaderDomain checks the buffer width against the guard's input domain. ReaderStep checks that the next count equals the previous count plus the accepted chunk and stays within the limit. StageExit checks both normal return flags.
* Publication checks the compiled adapter against the intended release rule in both directions. Accepting nothing would satisfy a safety-only check.
* FromContracts considers the last positive read, followed by EOF on acceptance. It assumes the child summaries and proves the expected decision against a widened total. It sees no child implementation. Oversize connects the guard and rejection flag to the adapter with unknown length and no digest pin. CompleteRelease checks the EOF flag on a valid response.

The conditional theorem FromContracts still passes with broken callers. Its assumptions remain mathematical hypotheses until the other obligations establish them. The [runner](run.py) only reports a proved parent when every required check passed in that build. A missing or skipped obligation leaves the result unknown unless a counterexample already refutes a required property.

## Change only the connection

Each temporary build wraps the existing call in a small adapter. The same .NET 11 assembly goes through DotNetProve and three loopback requests. Each request starts with a fresh copy of an existing file.

| Caller | Four leaf proofs | Parent decision | Observed outcome |
|---|---|---|---|
| Original forwarding | Pass | Proved | Published the valid file and preserved the previous file on both failures |
| Always report completion | Pass | Refuted | Published the staged prefix of an oversized stream |
| Always report digest match | Pass | Refuted | Published bytes that failed the requested digest |
| Always report digest mismatch | Pass | Refuted | Refused the valid download |

The HTTP cases exercise the same classes of failure as the symbolic witnesses. They do not replay each exact symbolic input. The oversized prefix size can vary with network chunking.

## Recover the reader summary from source

Run `dotnet run -c Release -- stage fetch/Download.g.cs`. The [Roslyn reader](../../StageSummary.cs) uses symbol slots to recognise one loop shape across renamed locals and parameters. It checks the zero initial count, fixed buffer, order of reads, guard, writes and hash operations. The result gives the source digest, width, line numbers, completion flags and counter update. Unsupported changes such as swapping guard arguments or writing to the input stream return unknown. The runner stops if it cannot establish a summary.

The runner projects those choices into the [proof fixture](Composition.cs.txt). For the following three builds we left the caller and both predicate implementations alone. Every leaf proof and the adapter proof still passed.

| Change inside StageAsync | Failed obligation | Observed behaviour |
|---|---|---|
| Report success on rejection | StageExit and Oversize | Published 10,485,760 bytes of a 10,485,761-byte response in this run |
| Report failure at EOF | StageExit and CompleteRelease | Rejected a valid 11-byte document |
| Replace the running count with the latest chunk size | ReaderStep | Published all 10,485,761 bytes |

The first fault produced the same visible symptom as a caller ignoring completion. The distinction is in the evidence. A failure in StageExit implicates the reader. A failure in Publication implicates the connection.

## Does the caller act on the decision?

Run `dotnet run -c Release -- flow fetch/Program.cs`. The [control-flow extractor](../../PublicationFlow.cs) starts at a normal return from staging. It follows Roslyn's normal successors twice, once for each decision outcome. The question is whether execution reaches the data move. The second move updates cache metadata and is tracked separately by its destination.

In the output, `denied` and `accepted` each indicate whether the move is reached for that decision. The required pair is false, true. The runner projects the pair into DeniedPreserves and AllowedReplaces. The latter checks that the approved path reaches the operation. The operating system can still refuse the write.

| Caller | Move on denial | Move on approval | Observed effect |
|---|---|---|---|
| Original | No | Yes | Preserved both rejected targets |
| Discard the result | Yes | Yes | Published both rejected downloads |
| Reverse the branch | Yes | No | Also refused the valid download |
| Move before checking | Yes | Yes | Reported both failures after replacing the files |

All three faulty callers still passed the entire decision subtree. With the early move even the process exit codes and JSON statuses matched the original across all three requests. The target bytes exposed the problem. The probe compares each target with a distinct pre-existing sentinel and checks the downloaded content.

The analysis uses method signatures for staging and the decision to bind the branch in isolation. It recognises the specific FetchAsync local function, direct Boolean call and two named File.Move destinations. Missing or duplicate data moves and unresolved branches on the path yield unknown. The IL checks operate on the extracted reachability pair. They depend on that projection being faithful. Exceptions, indirect writes, aliases and arbitrary side effects are outside this analysis.

## Are the published bytes the ones we hashed?

The reader starts with a fresh file and a fresh SHA-256 state. On each accepted read of N bytes, the write and hash calls must consume the same buffer, starting at zero, for exactly N bytes. Checking only that the two lengths agree would let both calls consume zero bytes. The loop recogniser fixes the buffer, offsets and order. WritePrefix and HashPrefix check each projected length independently.

The caller must open the staging path with CreateNew, pass that stream to the reader, then move the staged file without changing it. PreservedUntilMove models the recognised path as either preserving each byte or replacing it with zero. Other intervening effects, a different output path or append mode leave the result unknown.

The extra loopback request uses a known 16,643-byte pattern, longer than two full buffers. The manifest pins its SHA-256. The harness independently compares the saved bytes with the source and hashes the saved file. Each of these three variants preserves the decision and control-flow checks.

| Change | Refuted obligation | Pinned request |
|---|---|---|
| Write zero bytes per read | WritePrefix | Published an empty file and reported the expected digest |
| Hash zero bytes per read | HashPrefix | Rejected the valid file and preserved the previous target |
| Overwrite the closed stage with zeros before moving | PreservedUntilMove | Published the correct length and reported the expected digest, but the saved bytes differed |

The recorded source, reported and target digests are in the pinned entries in [observed.json](observed.json). This experiment assumes exclusive access to the directory, stable inputs, ordinary stream semantics and a faithful file move. It cannot exclude another process changing the file or prove the cryptographic implementation.

## Scope and replay

The adapter, proof obligations and dependency graph are hand-written for the HTTP 200 path. The proof checks a projection of the recognised source. Its correspondence to the compiled async state machine remains an assumption. It also assumes the stream honours the requested width, successful writes transfer the supplied bytes, and the caller passes truthful state to the adapter. The runtime probes exercise those assumptions on selected paths. We have no general proof of the async loop, digest computation, file replacement, exceptions, concurrency, cache or native executable.

Run from `research/` with the .NET 10 tool host, .NET 11 SDK, Python 3 and access to DotNetProve 0.1.6.

```sh
sh fetch/composition/run.sh
python3 fetch/composition/test_composition.py
```

The experiment expects the twelve negative controls to fail their specified obligations. Each build runs in a temporary directory. The checked-in client stays unchanged.

## How much evidence survives a change?

Run `sh fetch/composition/run.sh --incremental` to repeat the comparison. Run `python3 fetch/composition/test_incremental.py` to check the [recorded dependency graph and results](incremental.json).

Start with the 16 proved obligations in the original build. Each of the twelve variants starts independently from that baseline. The [IL reader](../../ProofClosure.cs) follows direct calls from each proof method. It fingerprints the compiled method body, signature, locals, flags and attributes and records the called methods in order. Constants can disappear into the caller's IL, so a change can invalidate the proof method itself.

The [replay](incremental.py) reuses a positive result only when its entire reachable method graph matches. It asks DotNetProve to recheck each affected obligation with `--only`, then recomputes the parent decisions. It runs the full verifier separately on the same assembly and requires equality of every proof status and parent result. The HTTP probes always run.

| Example change | Rechecked | Reused | Why |
|---|---:|---:|---|
| Overwrite the staged file | 1 | 15 | Only PreservedUntilMove changed. Its result feeds content and fetchDecision. |
| Reset the counter | 1 | 15 | ReaderStep calls Stage.Next. |
| Ignore the digest | 3 | 13 | Three obligations call Connection.Allow. |
| Move before the decision | 2 | 14 | Both branch obligations call ReachesMove. |

Across all variants the incremental pass reused 169 of 192 results. All 23 fresh results and 169 reused results matched the clean runs. A changed dependency can still satisfy its contract. This is why the list of checks repeated can be longer than the list refuted.

These are counts of proof obligations. The experiment also pays for extraction, compilation, verifier startup, clean comparisons and runtime probes. It establishes no wall-clock saving.

Reuse lasts for one run with a fixed compiler, verifier, CoreLib, harness and group graph. The reader supports this fixture's scalar methods and direct in-module calls. Unsupported operands, recursion and changed proof sets stop the comparison. Raw IL tokens can cause extra invalidation. The source projections are rebuilt each time and remain trusted assumptions. The experiment does not authorise reusing proofs across arbitrary assemblies, tool upgrades or changes in the meaning of a contract.

## What if the file changes after the client exits?

The import and archive jobs both depend on a file being handed over intact. Can they use evidence collected when the download finished?

The [handoff experiment](assumptions.py) builds the original client once. A loopback server supplies a pinned payload. The first requirement checks the target immediately after the client exits. The second also checks the bytes a consumer reads later. The test harness schedules a second write between those reads in the shared trial. It replaces the contents with the same number of zero bytes. In the isolated trial, it publishes afresh and allows the consumer to read without interference.

| Change | Handoff and both input requirements |
|---|---|
| Immediate read agrees with the expected SHA-256 | Supported |
| Require a delayed read, offer only the original evidence | Unknown |
| Consumer observes the changed file | Refuted |
| Offer the shared trial's failure for a new isolated publication | Unknown |
| Both reads in the isolated trial agree | Supported |
| Withdraw the observation | Unknown |

The evidence key includes the assembly hash, version and hash of the requirement text, trial and expected payload digest. Trial names are local to this experiment. A positive observation supports those particular reads. It cannot prove continuous file stability. Import and archive are illustrative downstream requirements, not implemented jobs.

Only the handoff and its two consumers need reassessment after each change. The publication-only branch retains its scoped IL proof. The incremental path reuses all 16 IL checks through five transitions. For comparison the runner independently invokes DotNetProve on the same assembly at each step and recomputes the whole graph against the same recorded observation. All six comparisons matched. The two paths share the observation evaluator. Separate tests cover missing, stale and contradictory evidence.

From `research/`, run `sh fetch/composition/run.sh --assumptions` for a fresh experiment or `python3 fetch/composition/test_assumptions.py` to replay the [recorded transitions](assumptions.json).

## Can we replace a failed handoff?

Run `sh fetch/composition/run.sh --recompose` to repeat the assumption experiment and build ten small .NET 11 consumers from [reviewed fragments](handoff/). The [recipe](handoff/recipe.json) asks for delivery of pinned bytes after a delay. The publisher stays fixed. The original claim about the path is still refuted. The new question is what the consumer receives.

A test callback replaces a 16,643-byte document with zeros of the same length at one of two points. The harness compares the output byte for byte with the source. Every candidate also has to deliver an unchanged file and reject a wrong SHA-256 pin.

| Strategy | Replacement during delay | Replacement just before use |
|---|---|---|
| Check before delay, reopen at use | Wrong bytes | Wrong bytes |
| Check after delay, reopen at use | Rejected | Wrong bytes |
| Verify after delay and use that same array | Rejected | Correct |
| Verify before delay and keep that array | Correct | Correct |
| Verify and return through different aliases | Correct | Correct |
| Flip one bit through an alias after verification | Wrong bytes | Wrong bytes |

The [selector](recompose.py) tries to retain the current implementation, then takes the first eligible alternative in recipe order. If rejection on change is acceptable, VerifyAtUse qualifies. If delivery is required after a successful capture, the current recipe prefers DefensiveCopy among eligible choices. With no payload retention allowed across the delay, none of these ten can meet the delivery requirement. Retained bytes sum the lengths of distinct arrays used across the delay. They do not measure peak memory or garbage collection.

The selected source is compiled again with NativeAOT and all four probes repeat. Finally the unchanged publisher downloads a fresh document. The native consumer receives its actual output path. The path changes before use while the consumer still delivers the original bytes. Compare the three hashes in [the integration result](handoff/observed.json).

This is a bounded behavioural experiment with a trusted pin, a fresh publication and two deterministic replacement schedules. It cannot recover previously lost bytes. The original publisher's IL proofs do not cover the new consumer. Only the temporary probe modifies test files. Run `python3 fetch/composition/test_recompose.py` for the recorded checks.

## Was the array that passed verification still intact?

The [Roslyn analysis](../../Handoff.cs) reads the assembled Deliver function. Each File.ReadAllBytes call gets its own origin. A local assignment copies the origin. The analysis follows the argument to Matches and the returned expression, tracking reads across the delay and writes to the verified array. The [recorded flows](handoff/observed.json) include line numbers and the digest of the analysed source.

In [Alias](handoff/Alias.cs.txt), three names refer to one payload. Checking one alias and returning another passed all four probes and cost one retained payload. [MutateAlias](handoff/MutateAlias.cs.txt) returned the very array it checked, but changed one byte through another name. Even on the stable path the consumer received different bytes.

The selector requires both the verified content version and passing behavioural evidence. It rejects a source hash mismatch. The delivery policy also requires capture before the delay. The fragment names still identify the reviewed executable set and preference order. They no longer specify retention.

To inspect an assembled harness run `dotnet run -c Release -- handoff path/to/Program.cs`. This is a restricted source analysis of straight-line local aliases and a specific byte mutation. It assumes the fixed harness, file-only callbacks and ordinary library semantics. Reassignment, arbitrary helper calls and additional branches return unknown. Logical retention describes use across a boundary, independently of runtime object lifetime.

## Does a defensive copy preserve verification?

A read introduces an array identity and a content version. An alias shares both. A recognised byte-array Clone allocates a separate identity and inherits the source version at that statement. A write through any alias advances the version of the affected array. The verifier records the version it checked. The selector compares that with the version reaching the consumer.

| Order of operations | Returned content | Stable file probe |
|---|---|---|
| Copy, verify original, return copy | Verified version | Correct |
| Verify, copy, change original, return copy | Verified version | Correct |
| Verify, change original, copy, return copy | Later version | Wrong bytes |
| Verify, copy, change copy through alias, return copy | Later version | Wrong bytes |

[DefensiveCopy](handoff/DefensiveCopy.cs.txt) and [LateCopy](handoff/LateCopy.cs.txt) differ only in when the original is changed. Both return a new object. Only the first preserves the checked bytes. The recipe places DefensiveCopy before Capture to exercise the new path in NativeAOT. This ordering makes no performance claim. The original and clone coexist briefly, but only the copy is used across the delay.

The [flow records](handoff/observed.json) distinguish sameSnapshot (same array and version) from sameContent (same version). Version IDs are local to one analysis. Different versions mean equivalence was not established. Two independent reads can happen to agree, and two writes could cancel each other. The analysis conservatively declines both cases.

These probes use a nonempty payload because the mutation controls flip a bit in the first byte. The clone experiment models the explicit byte-array Clone pattern. The range experiment below adds fixed array slices.

## Which bytes are still covered?

The [range recipe](handoff/ranges.json) pins the complete 16,643-byte document and asks for bytes 4 through 11 in their original order. The consumer can retain eight payload bytes across the delay. It still reads the whole document to check the pin.

Roslyn maps each copied slice back to coordinates in the original read. An alias writes to the same array. A slice copies the versions of the bytes in its interval. The digest check freezes the versions it observed. A subsequent write outside the returned interval leaves its evidence intact. The selector checks coverage, offset, length and order separately.

| Candidate | Returned bytes covered by the original check? | Observed result |
|---|---|---|
| Shifted to [5,13) | Yes | Wrong offset |
| Reverse [4,12) | Yes | Wrong order |
| Flip byte 11 via alias before slicing | No | Last byte changed |
| Flip byte 12 via alias before slicing | Yes | Correct |
| Slice [2,14), then [2,10) within that copy | Yes | Correct |

The recipe preferred the outside-write control over the nested copy so the native replay exercises the exclusive upper boundary. In the [recorded run](handoff/range-results.json) the independent Python slice and the native consumer's output matched byte for byte after the original file was replaced. The eight-byte output has its own digest. Its connection to the full-document pin depends on the verified read and subsequent transformations.

Run `sh fetch/composition/run.sh --ranges` for the builds and probes. Run `python3 fetch/composition/test_ranges.py` for the range regressions after building Plane in Release mode. The analysis supports nonempty literal byte-array ranges, constant-index bit flips and whole-array reversal. Dynamic bounds, slicing a reversed array and arbitrary helper calls remain unknown. Each candidate has a minimum input length. The outside-write control needs at least 13 bytes. These are source checks and behavioural probes on a fixed payload.

## What does an eight-byte view retain?

The [view recipe](handoff/views.json) still asks for bytes 4 through 11. This time the publisher provides a 10 MiB array. Each consumer reads and checks the complete payload. The budget concerns the logical payload storage held across the delay.

The [view](handoff/View.cs.txt) borrows the original array and calls ToArray only at delivery. The [copy](handoff/CopyEight.cs.txt) takes a slice before the delay. Roslyn follows the view back to the array and consults the current byte versions at materialisation. Multiple references to the same backing array count once.

| Candidate | Visible bytes | Backing bytes | Delivered bytes |
|---|---:|---:|---|
| Read-only view | 8 | 10,485,760 | Correct |
| View after an alias changes byte 11 | 8 | 10,485,760 | Wrong |
| View after an alias changes byte 12 | 8 | 10,485,760 | Correct |
| Copy before an alias changes byte 11 | 8 | 8 | Correct |

A separate instrumented build called MemoryMarshal.TryGetArray just before the delay. The observed offsets, lengths and backing array sizes are in the [probe records](handoff/view-results.json). The view pointed at offset 4 in the original buffer. The copy began at offset 0 in its own array. These observations establish backing storage for the retained value. They do not measure heap residency, collection time, total allocation or peak memory.

The uninstrumented candidates ran the four existing challenges. An eight-byte budget selected CopyEight. A budget of 10 MiB admitted the preferred View. The selected copy also ran as a .NET 11 NativeAOT consumer against a fresh publication and delivered the requested bytes after the file changed.

Run `sh fetch/composition/run.sh --views` to rebuild the experiment or `python3 fetch/composition/test_views.py` to check the records and additional source examples after a Release build of Plane. Recognition covers the explicit ReadOnlyMemory<byte> array constructor with fixed bounds, local aliases and ToArray. Unmodelled view constructors and bounds remain unknown.

## Can we verify the whole document while keeping eight bytes?

The caller wants bytes [4,12) in order. Its SHA-256 pin covers the entire 10 MiB document. If the very last byte changes, the reader must refuse delivery even though it found the requested bytes in the first read.

The [recipe](stream/recipe.json) prefers Whole and allows 65,536 bytes of managed allocation per read. Whole loads the document into an array. Streamed hashes successive reads into a single digest, reusing a 4 KiB buffer and copying each overlap into a private eight-byte array. It releases the array after EOF only if the length, copied count and digest pass.

| Build | Managed bytes per read, five warm samples | Runtime cases passed |
|---|---:|---:|
| Whole | 10,486,256 to 10,494,400 | 23/23 |
| Streamed | 4,720 to 4,776 | 23/23 |
| Streamed, .NET 11 NativeAOT | 4,720 | 23/23 |

The budget rules out Whole. The [measurements](stream/observed.json) cover opening, reading, hashing, extracting and disposing on the calling thread after one warm-up. They exclude output, test fixture changes and unmanaged allocations. They do not measure process peak memory or the publisher.

DotNetProve checked five managed IL obligations. For offsets from zero through 10 MiB and chunk sizes from 1 through 4,096, the intersection selects exactly the overlapping indices and the copy fits both buffers. ByteOrder checks the source and destination of each included index. Progress checks that adding the chunk overlap to the expected prefix count gives the expected count at the next offset. The release predicate requires a matching digest, an allowed length and eight copied bytes. The proof treats digest equality as an input. Loop progression, hashing, file operations and native execution rely on runtime evidence.

The probe forces short reads, interrupts the stream after 4 KiB and checks for premature output between reads. It also tries a corrupted final byte. In the integrated replay the native consumer delivered the requested slice even after replacement of the published file. Both candidates use reviewed C# templates specialised to the recipe interval.

Run `sh fetch/composition/run.sh --stream` to rebuild, prove and replay. Run `cd fetch/composition && python3 -m unittest test_streaming` to check selection against the saved evidence.

## What if the requested bytes cross a buffer boundary?

Change the recipe from [4,12) to [4092,4100). On full reads the first chunk contributes four bytes and the second contributes four. A shorter first read can change that split. The expected result is always the same Python slice of the original document.

The [crossing recipe](stream/crossing.json) supplies two integers. Plane validates them, computes the length and renders the reader, whole-file control and five IL checks. The proof describes the interval in document coordinates independently of the reader's clipping helpers. A separate prefix calculation counts how many requested bytes precede a given position. Checking that count for one step still leaves the actual loop and byte order to runtime tests.

In the [crossing replay](stream/crossing-observed.json) both managed readers and the native streaming build matched all 23 expectations each, including 12 forced read widths. Those fixtures use deterministic SHAKE-256 output because the published test document repeats every 256 bytes. An incorrect page offset could otherwise return identical bytes. The native build again allocated 4,720 managed bytes in each of five measured reads.

As a negative control, Plane compiled the new checks against the old reader. Four were refuted. CopyBounds now checks the actual offset helpers and correctly passes for either eight-byte interval. An old reader can fit its output array perfectly while extracting the wrong bytes. Selection also rejects saved observations for a different interval.

Run `sh fetch/composition/run.sh --stream-crossing` for the experiment and its controls. The generator specialises reviewed templates. This experiment covers two intervals and leaves arbitrary source synthesis open.

## Can the reader put the right bytes in the wrong order?

Change the destination of each chunk from `first - Start` to `End - last`. The interval, number of bytes, buffer bounds and release rule all still pass. The reader validates the document digest in every run. Only the read schedule changes.

| Maximum read size | Requested bytes per chunk | Result in hex |
|---:|---|---|
| 2,050 | All eight in the second read | `fcfdfeff00010203` (correct) |
| 4,096 | Four in each of two reads | `00010203fcfdfeff` (halves swapped) |
| 1 | One per read | `03020100fffefdfc` (reversed) |

For any included document index i, ByteOrder adds its displacement within the overlap to each offset returned by the reader. The source must equal i minus the chunk offset and the destination must equal i minus the recipe start. DotNetProve refuted this property for the [mirrored reader](stream/crossing-observed.json) before the runtime replay. Selection requires all five proofs even when the examples pass.

This proves the helper arithmetic under the stated bounds. The replay still exercises the actual Span copy. A change that bypassed the helpers at the call site could escape the arithmetic checks.

## Does the caller use the proved result?

Keep the helper correct. Call `Destination(first, last)`, discard its result and pass `End - last` to the destination span. ILSpy shows a `pop` immediately after the helper call. All five proofs pass. Counting calls also misses the defect.

| Crossing reader | Helper obligations | Reviewed Reader.Read IL | Result with 4 KiB reads |
|---|---|---|---|
| Original | 5 proved | Matches | Correct |
| Mirrored helper | ByteOrder refuted | Matches | Halves swapped |
| Ignored helper result | 5 proved | Differs | Halves swapped |

[Selection](streaming.py) now requires both kinds of evidence for Streamed. The [reviewed listing](stream/Read.il) loads the result array, first and last indices, calls Destination, then passes the returned offset straight to AsSpan. The original [comparison](copy_site.py) checked the entire managed method listing from ILSpyCmd 10.1.0.8386, stripping indentation, empty lines and standalone comments. Both eight-byte recipes share this caller. That first version rejected even a harmless temporary local.

The comparison remains specific to this fixture. It cannot establish semantic equivalence for arbitrary IL or prove the generated native instructions. The NativeAOT replay still checks behaviour separately. Run `sh fetch/composition/run.sh --stream-crossing` to reproduce the [paired controls](stream/crossing-observed.json).

## Can a verified offset travel through a local?

Move `Destination(first, last)` into a temporary before computing the source span. The Release compiler now stores the target in local 10, shifts the span to local 11 and changes branch addresses. The old listing comparison rejects it.

The [analyser](copy_site.py) follows the IL stack and locals inside the straight-line copy block. At CopyTo it compares the reconstructed source and destination expressions with those in the reviewed method. It checks the surrounding instructions and branch targets after renumbering labels. Unknown operations, branches into the block and changes to the surrounding logic fail the check.

| Managed variant | Five helper proofs | Exact listing | Copy expressions | 4 KiB read |
|---|---|---|---|---|
| Direct | Pass | Same | Same | Correct |
| Temporary | Pass | Different | Same | Correct |
| Overwritten temporary | Pass | Different | Different | Halves swapped |

The overwrite uses `target = End - last - target + target`. It reads the verified value twice and cancels it out. Tracking whether a value was ever used would miss this. The analyser rejects the changed expression without needing to simplify the arithmetic. This also means it can reject harmless algebraic rewrites.

The [crossing replay](stream/crossing-observed.json) retains the alternative listing so selection can recheck it. The temporary passed all 23 managed runtime cases. NativeAOT still exercises the original selected reader. This spike supports one extra integer local and the reviewed span operations. It leaves general control flow open.

## What if only one branch changes the offset?

Both managed readers call Destination on either side of a read-size comparison. One adds 1 to its result when a read returns exactly 4,094 bytes. The two paths rejoin before the same span copy. The original 23 cases and all five helper proofs passed for both readers.

The [IL analyser](copy_site.py) follows both arms through the shared copy and compares each pair of span expressions with the reviewed pair. The initial selection rule required agreement on every arm. The [replay](stream/crossing-observed.json) records the listings and per-path results before trying a new read schedule.

| Variant | size != 4094 | size == 4094 | Selected in isolation | Targeted output |
|---|---|---|---|---|
| Both arms use Destination | Matches | Matches | Yes | `fcfdfeff00010203` |
| Rare arm adds 1 | Matches | Differs | No | `00fcfeff00010203` |

The harness takes the equality value from the compiled guard and uses it as the read cap on a local fixture. The first read contributes bytes fc and fd. The faulty path writes them one place late, leaving position zero empty. The next read starts at output position two and overwrites fd.

Run `sh fetch/composition/run.sh --stream-crossing` to reproduce the comparison. Both variants run as managed code. The initial check recognised one forward comparison of read size with a constant, two arms and one join. It checked both arms even if a condition was unreachable. A different expression on its own does not prove a defect. Here the independent slice comparison demonstrates one.

## Can the differing branch actually run?

Apply the same one-byte adjustment under three different guards. Each reader passes the five helper obligations and the same 23 ordinary cases. Only the conditions under which it changes the destination differ.

| Guard in the copy block | Z3 result for [4092,4100) | Decision in isolation |
|---|---|---|
| size == 4094 | Feasible at offset zero | Reject. The targeted read corrupts the output. |
| size == 4097 | Exceeds the requested read count | Eligible |
| offset == 4100 | The read starts after the last requested byte | Eligible |

The [analyser](copy_site.py) checks the surrounding caller against the reviewed IL and decodes one equality or inequality on size or offset. For a differing arm it asks Z3 whether any integer offset and size satisfy that guard and all these constraints.

* The offset is nonnegative and the read returns 1 through 4,096 bytes. This assumes a stream that honours the requested count.
* The chunk ends at or before the reader's 10 MiB limit.
* The offset is below the recipe end and the chunk ends strictly beyond the recipe start. The Intersection proof connects this overlap rule to the reader's copy guard.

Only an unsatisfiable query can excuse a differing arm. Selection rechecks the saved listing and solver result for the current interval. A changed outer caller, unsupported branch, missing solver or unknown answer leaves the difference unresolved. Moving the range to [4093,4101) makes offset 4,100 feasible with a single byte.

A satisfying assignment describes a possible chunk. It does not establish that a particular stream produces that chunk or that a differing expression changes the result. For the reachable fixture the model gives a first-read cap of 4,094. The subsequent replay confirms the error.

Run `sh fetch/composition/run.sh --stream-crossing` with `z3` on PATH (tested with 4.16.0). The [record](stream/crossing-observed.json) preserves both the mismatched expressions' path results and the reachability decisions.

## What if the first reachable example works?

The lateBranch variant changes the destination at offset 4,097 by adding the read size minus one. A one-byte read passes through that code and adds zero. All 23 ordinary cases pass, including one-byte reads. The helper proofs also pass. The caller analysis rules out selecting the variant before replay.

Z3 minimises offset and then size. Plane fills the prefix with 4 KiB reads and a short remainder, then asks for the modelled chunk. The probe logs the actual position and count of each read through EOF. The harness checks those observations against the plan before comparing the output with a Python slice of the 4,352-byte fixture.

| Read caps through the target | Third read (offset, size) | Returned bytes |
|---|---|---|
| 4096, 1, 1 | 4097, 1 | `fcfdfeff00010203` (correct) |
| 4096, 1, 2 | 4097, 2 | `fcfdfeff00000103` (wrong) |

After the first match the search excludes just the pair (4097, 1). The branch remains eligible for exploration. On the second trial the reader shifts two bytes one position to the right. The following read overwrites the last of them. The digest of the input still matches.

The [record](stream/crossing-observed.json) keeps the first model, matching trial and counterexample separately. The harness allows four trials per control. Exhausting that budget leaves a difference unresolved and fails the expected-defect experiment. Exclusions never enter the solver query used by selection.

Run `sh fetch/composition/run.sh --stream-crossing` to replay. The branch controls run on managed .NET 11. The ordinary NativeAOT allocation measurement now includes 16 additional bytes per read for the probe's schedule fields.

## Can we ask for the first read that changes the destination?

The previous search asked whether a read could enter the branch. For the new experiment both callers take the same branch at offset 4,097. Let D be the result of the reviewed Destination call. Plane reconstructs the expression passed to the destination span from each compiled caller.

| Expression | Smallest reachable size | Smallest size giving a different index | Selection |
|---|---:|---:|---|
| D + size - size | 1 | None | Eligible |
| D + size - 1 | 1 | 2 | Reject |

The [solver query](copy_site.py) keeps the read, overlap and branch constraints. It adds a requirement that the candidate index differs from D modulo 2^32. This models unchecked 32-bit addition and subtraction, including intermediate wraparound. Both expressions share the same D. Leaving D unconstrained allows the comparison to stand for every result of that call.

For the faulty variant, the very first distinguishing schedule is 4,096, 1, 2. The managed reader returns `fcfdfeff00000103` instead of `fcfdfeff00010203`. The harness then runs the older reachability-only model as a control. Its one-byte third read returns the expected result.

For the rewrite, Z3 reports the branch reachable and the difference query unsatisfiable. The selector rechecks both results against the listing and recipe. In this first comparison the source span, destination array, helper arguments and surrounding code had to match the reviewed fixture. Unsupported expressions and unknown answers remain ineligible. A possible offset difference alone cannot establish different output bytes, so the replay remains necessary.

Run `sh fetch/composition/run.sh --stream-crossing` and compare `rewrite` with `lateBranch` in the [record](stream/crossing-observed.json).

## Which copy argument changed?

The first read returns 4,094 bytes. To extract [4092,4100) the reader should copy two bytes from buffer index 4,092 to result index zero, then take six more from the next read. These managed controls all check the same input digest and report eight copied bytes.

| Caller | First copy (source, destination, length) | Returned bytes | Decision |
|---|---|---|---|
| Equivalent rewrite | (4092, 0, 2) | `fcfdfeff00010203` | Eligible |
| Source one byte early | (4091, 0, 2) | `fbfcfeff00010203` | Reject |
| Destination one byte late | (4092, 1, 2) | `00fcfeff00010203` | Reject |
| Short copy | (4092, 0, 1) | `fc00feff00010203` | Reject |

In the source example both bytes come from the verified chunk and fit in the buffer. They describe the wrong interval. In the short copy the caller increments its counter by the intended length even though it passed a smaller length to AsSpan. The counter reaches eight with one result byte still at its default value.

The [IL comparison](copy_site.py) keeps the buffer and result array fixed. For each reachable arm it compares source index, destination index and length independently. When an expression differs, Z3 checks for a different 32-bit value under the branch constraints. For the equivalent rewrite all three arguments add a delta. On the 4,094-byte arm the delta is size minus 4,094. Elsewhere it is zero. Neither arm can change any of the three values.

The [crossing record](stream/crossing-observed.json) includes the per-argument findings and the observed output for each replay. Run `sh fetch/composition/run.sh --stream-crossing` to reproduce them. The comparison covers the reviewed branch shape and unchecked addition and subtraction. It treats the original arguments as independent symbols, so a rewrite relying on relationships between them may require further evidence.

## Did the counter measure the copy?

The helper proof checks how much the requested interval overlaps each read. The compiled caller can still pass a different length to CopyTo or add a different amount to the counter. Plane now follows the IL through the counter store. For a successful copy it checks two independent obligations.

1. The source span length must equal the requested overlap.
2. The stored counter must equal its previous value plus the length of the span actually copied.

The second comparison uses the captured span expression at CopyTo. Z3 checks differing arithmetic under the same guard and 32-bit rules as the copy arguments. The reviewed caller initialises the counter to zero. The counter tracks bytes copied, so placement and coverage still need their own checks.

| Caller | Bytes copied per step | Counter after each step | Staged result | Published |
|---|---|---|---|---|
| Equivalent counter rewrite | 2, 6 | 2, 8 | Complete | Correct slice |
| Short copy | 1, 6 | 2, 8 | Missing byte | Incorrect slice |
| Undercount | 2, 6 | 1, 7 | Complete | Nothing |
| Accurate count of a short copy | 1, 6 | 1, 7 | Missing byte | Nothing |

All four managed readers passed the five helper proofs and 23 ordinary checks. The targeted 4,094-byte read exposed the differences. The last two readers have the same external outcome for different reasons. Only the equivalent rewrite satisfies both obligations.

The selector uses the original assembly. A separate diagnostic build records the source span length, counter and staged bytes after each successful copy. Its read trace and publication must match the original replay. The [record](stream/crossing-observed.json) distinguishes those builds by hash. Run `sh fetch/composition/run.sh --stream-crossing` to reproduce.

## Can two wrong increments produce the right answer?

The catchUp reader undercounts by one on a 4,094-byte read. On other reads it derives progress from the position in the requested interval. Its next update silently compensates for the missing byte.

| Copy | Bytes just copied | Reported increment | Actual total | Reported total |
|---|---:|---:|---:|---:|
| First | 2 | 1 | 2 | 1 |
| Second | 6 | 7 | 8 | 8 |

The result and final count are correct. A consumer reading progress between those steps would see the wrong value. Plane rejects this candidate under the existing per-copy contract. A requirement about final output alone would ask a different question.

Before replay, the [predictor](copy_site.py) evaluates the length and counter expressions extracted from the managed caller. Each step receives the previous reported count. The predictor also sums the actual span lengths independently. For these complete matching-pin fixtures it predicts release from the final reported count. A separate diagnostic build records the intermediate values and the original build supplies the publication outcome.

Run `sh fetch/composition/run.sh --progress` to reproduce the [partition experiment](stream/progress-observed.json). Each of the seven gaps between eight requested bytes can be a read boundary. For each of the 128 combinations, the harness merges the preceding 4,092 bytes into the first read if that fits in the buffer. Otherwise it reads the prefix separately. The remaining file drains after the requested bytes. Bit zero in the recorded mask means a split after the first byte.

All 128 schedules returned the correct slice. The 32 that split after byte two without a split after byte one misreported progress. Predictions agreed with the observed span lengths and counters across 576 copy steps. This covers one schedule per partition on a 4,352-byte local file, with a reviewed caller and helper semantics. Other prefix schedules can produce different results for the same partition.

Run `sh fetch/composition/run.sh --stream-crossing` for the full recipe selection and proof replay, including the [catchUp example](stream/crossing-observed.json).

## Which observations does the caller depend on?

The [contract recipe](stream/contracts.json) asks three questions of the same four managed readers. With finalOutput the caller only sees the published slice. With firstComplete it also relies on the first completion decision. With perCopy it can rely on the running count after each completed copy. All require the reviewed byte placement, the five helper checks, the allocation limit and the ordinary runtime cases.

| Candidate | Final output | First completion | Per-copy progress |
|---|---|---|---|
| catchUp | Fails | Fails | Fails |
| finalise | Passes | Fails | Fails |
| completionOnly | Passes | Passes | Fails |
| direct | Passes | Passes | Passes |

The recipe deliberately puts direct last so the experiment exposes a change in eligibility. Plane selects finalise for finalOutput, completionOnly for firstComplete and direct for perCopy. This ordering makes no claim about comparative performance.

The previous partition sweep missed a useful example. Read six bytes, then 4,094. The second read covers all eight requested bytes and is the last read that can update the counter. The catchUp reader counts seven and withholds the correct slice. Reverse the read sizes and it counts one, then eight, releasing the correct slice. The finalise variant always sets its count to eight on a 4,094-byte overlap and otherwise derives the total from the interval position. In the reversed schedule it reports eight after only two bytes. The direct reader reports two, then eight.

### Why eight steps suffice here

The [bounded check](contracts.py) uses the compiled counter expressions and the reviewed copy semantics. It allows any prefix ending at or before byte 4,092. Every subsequent overlapping read must contribute at least one new byte. There are eight bytes to cover, so one through eight consecutive overlapping reads exhaust the possibilities. Z3 varies each read size from 1 through 4,096, including reads extending past the interval. Reads entirely outside the interval leave the counter alone.

For complete inputs with a matching digest, finalOutput asks whether the final counter could differ from eight. PerCopy asks whether any counter could differ from the cumulative overlap. Each queried counter uses the previous value and wraps at 32 bits. Selection rechecks the required obligation and declines unknown results. This argument assumes the reviewed stream and release rules. It covers the fixed interval and supported managed IL only. File operations, digest computation and the diagnostic observations have runtime evidence.

Run `sh fetch/composition/run.sh --contracts` with Z3 on PATH. The [results](stream/contracts-observed.json) include three schedules against all four readers, with separate instrumented builds for intermediate observations.

## Can the parent tell us which contract to check?

The [parent fixture](stream/Parents.cs.txt) has two consumers of a completed read. Both call Forward, which carries the bytes and a history of the progress samples. Download passes that record through Payload, which discards the history. History returns both fields.

The [analyser](parents.py) follows the two input fields through the compiled methods to the result constructor. It maps visible bytes alone to finalOutput and visible bytes plus counts to perCopy. Those field meanings are supplied by this experiment. No method name determines the contract. A third method reverses the samples using an unsupported operation. Plane leaves it unassigned.

| Parent | Inferred requirement | Selected reader | Reported counts on reads of 4,094 then 6 |
|---|---|---|---|
| Download | finalOutput | finalise | Omitted |
| History | perCopy | direct | 2, 8 |
| History forced to use finalise | perCopy | Control only | 8, 8 |

All three returned the same eight bytes. Removing direct from the candidates leaves Download working and History without a qualifying child.

Run `sh fetch/composition/run.sh --parents` to rebuild the managed readers, replay the contract checks and run the compiled parents. The [record](stream/parents-observed.json) includes the methods, inferred requirements, selections and observed results. The harness passes the original reader's output and its diagnostic build's recorded counts into the parent after each run. This tests a history of observations. Live callbacks, side effects, arbitrary control flow and general C# inference are outside the fixture.

## Can progress matter when the parent returns only bytes?

The two new [parents](stream/Parents.cs.txt) both compare the first reported count with the payload length. Neither returns the counts. SingleCopy returns the bytes only if the first copy completed the slice. EitherWay calls different helpers on each arm, both of which return the bytes.

The [analyser](parents.py) follows the compiled branch targets through helper calls and compares the two observable results. A change from bytes to no result makes the child's count relevant. If both arms project the same bytes, that comparison creates no additional obligation in this fixture.

| Parent and reader | Reads of 6 then 4,094 | Reads of 4,094 then 6 |
|---|---|---|
| SingleCopy with completionOnly | Returns bytes | Withholds |
| SingleCopy forced to use finalise | Returns bytes | Incorrectly returns bytes |
| EitherWay with finalise | Returns bytes | Returns bytes |

On the second schedule, finalise reports eight after copying two. The payload is correct. The decision to return it is wrong for SingleCopy. The replay checks the decision against the actual first span length, independently of the reported counter.

The original perCopy requirement was sufficient for SingleCopy. The narrower firstComplete contract preserves the one comparison the parent actually makes. EitherWay needs only finalOutput. This inference assumes completed reads with a nonempty history, pure supported helpers and the recognised first-count comparison. Unsupported branches and missing history leave the requirement unresolved.

Run `sh fetch/composition/run.sh --parents` and inspect the [decisions and forced comparison](stream/parents-observed.json).

## How much progress information is enough?

SingleCopy needs the answer to one question. Did the first copy cover the entire requested slice? For a completed, matching read, firstComplete requires successful final delivery and the following equivalence.

```text
(first reported count == 8) == (first copy covered all 8 bytes)
```

The [solver](contracts.py) searches for either kind of disagreement. With reads of 4,094 then 6 the finalise reader says complete after two bytes. With reads of 6 then 4,094 the catchUp reader reports seven after covering all eight. Either discrepancy rules out a reader.

The completionOnly fixture leaves its count at zero until the last requested byte has been copied. When the two copies cover one and seven bytes, it reports zero then eight. SingleCopy correctly withholds the result. History would show zero where its user expects one. The same child can therefore satisfy the decision and fail the history requirement.

The [parent replay](stream/parents-observed.json) checks both consumers against the same observations. Returning a history on either branch still requires perCopy. If completionOnly is unavailable, direct also proves firstComplete. This experiment derives the requirement for one recognised comparison in the fixed eight-byte fixture.

## Can two parents share a reader?

Run `sh fetch/composition/run.sh --parents` and inspect `shared` in the [replay](stream/parents-observed.json). SingleCopy only publishes a slice if the first copy completed it. Report changes between builds. The selector reads the compiled bodies of both parents each time. It checks every distinct requirement against the same reader record, then takes the first qualifying reader in recipe order.

| Report implementation | What Report exposes | Eligible readers in order |
| --- | --- | --- |
| Download | Final bytes | completionOnly, direct |
| EitherWay | Same bytes on either branch | completionOnly, direct |
| History | Bytes and every count | direct |
| Unsupported | Unrecognised transformation | None established |

Changing Report to EitherWay adds a conditional without changing the selection. Changing it to History makes the old choice observably wrong. For reads of 4,094 and 6 bytes, the requested slice starts at offset 4,092. Two bytes are copied before the second read. The stale Report replay shows `0,8` while the replacement shows `2,8`. SingleCopy withholds the bytes in both cases.

The parents run separately against the same recorded payload and diagnostic samples on three schedules. This tests a shared implementation choice for a fixed eight-byte slice. Concurrent access to a live reader and interference between callers remain open. The selector requires explicit evidence for each requested contract, even when a stronger property might imply another.

## Can one proof serve both parents?

Run `python3 fetch/composition/implications.py` to repeat the [implication experiment](stream/implications-observed.json) using the saved parent IL and reader evidence. The default selector above remains the control. With `derive=True`, the selector can fill a missing obligation after rechecking a premise on that same reader. A recorded failure or unknown result blocks substitution.

For each possible number of overlapping copies (one through eight), Z3 looks for a schedule and unsigned 32-bit counter samples satisfying the premise while violating the target. The samples are free variables. No particular reader's update algorithm is assumed. Both checks use the same schedule constraints and contract predicates as the compiled-reader analysis.

| Given | Can establish | Cannot establish |
| --- | --- | --- |
| Exact progress after each copy | First-copy decision and final count | |
| Correct first-copy decision and final count | Final count | Exact progress |
| Final count | | First-copy decision or exact progress |

Remove the firstComplete result from direct. History and SingleCopy can still share it because perCopy implies firstComplete. Now remove the perCopy result from completionOnly. On reads of 4,093 and 7 bytes the slice overlaps by one and seven bytes. Counts of zero and eight yield the right decision about the first copy, yet the first count is wrong. The diagnostic replay independently recorded those counts.

This implication covers the accounting predicates for [4092, 4100) under the existing contiguous-read model. Copy correctness, helper proofs, observed outcomes and allocation checks remain separate requirements. The experiment reruns Z3 and reads saved observations. It does not rebuild the readers or measure a speedup.

## Does the implication depend on eight bytes?

Run `python3 fetch/composition/symbolic.py` for the [symbolic results](stream/symbolic-observed.json). The opt-in selector now uses this rule after checking the candidate's own premise. The earlier bounded search remains an independent comparison.

Take a nonempty slice [start, end) and a completed sequence of contiguous, positive overlaps. The first overlapping read ends at p. Its contribution is min(p, end) minus start. That equals the requested length exactly when p reaches or passes end. A reader reporting exact cumulative progress also reports the requested length at the last copy. Those two observations suffice for firstComplete, however many copies intervene.

Z3 uses mathematical integers and leaves the intermediate observations unconstrained. Every exact history must satisfy these endpoint conditions. Proving the weaker parent decision from just those conditions therefore covers every exact history. Endpoint agreement alone cannot certify an implementation's intermediate counts.

For every length L of at least two, consider copies of one and L minus one bytes. Reporting zero then L preserves the completion decision while losing the exact first count. Reporting L both times preserves the final count while making the wrong decision. For a single byte there is only one positive overlap, so all three conditions coincide.

Two controls explain the assumptions. Counting a whole read can include bytes before the slice. For [3, 7), a read of [0, 4) has size four but contributes only one. And a correct first count alone permits a wrong final count.

The abstract model permits arbitrarily large copies and counters. A concrete reader may impose smaller limits. The IL check still covers only the original eight-byte fixture. A general implication cannot extend that evidence to another slice or establish machine arithmetic safety.

## Does the compiled counter stay exact after every read?

Run `python3 fetch/composition/induction.py` to repeat the [induction checks](stream/induction-observed.json) on saved IL evidence. The earlier search enumerated up to eight overlapping copies. Here one step covers any prior number of reads.

At the start of each iteration, the count should equal the number of requested bytes already passed by the stream offset. For [start, end), that is zero before start, offset minus start inside the slice, and end minus start thereafter.

1. Both offset and count begin at zero.
2. Assume the count is correct. Advance by any accepted read of 1 to 4,096 bytes. Skip the update when there is no overlap. Otherwise apply the expression extracted from the compiled copy block, including any recognised branch and signed 32-bit wrap. Ask Z3 whether the new count can disagree with the new offset's coverage.
3. If the offset has reached the end, the invariant implies the full count. Early EOF makes no such promise.

Each premise must have a satisfying example. The step failed for three variants. A failed inductive step alone might describe an unreachable state, so the report also gives a recorded first-overlap mismatch for each. For example, finalise reported eight after copying two.

The direct update passed for all nonempty slices with nonnegative signed 32-bit endpoints and accepted offsets. The last legal increment can reach 2,147,483,647. Relaxing the guards in a synthetic control lets the same update report -2,147,483,648 on the next byte.

This is a conditional proof of the counter expression. It assumes the modelled overlap helpers, initialisation, stream behaviour and offset guard. The compiled fixture still has an eight-byte destination and a 10 MiB input limit. This experiment does not generalise the compiled allocation, helper proofs, payload correctness or release behaviour. It leaves selection unchanged.

## Can Plane discover a weaker invariant?

Run `python3 fetch/composition/discover.py` for the [discovery replay](stream/discovery-observed.json). On reads of 4,093 then 7 bytes, direct, finalise and catchUp all report one byte followed by eight. From that example alone they look interchangeable.

The experiment supplies three questions about the eight-byte slice. Has the stream covered the slice? Does the counter say eight? Does the counter agree with the number of bytes covered? There are five consistent combinations of answers. Plane starts with the initial state and the combinations observed on one schedule.

For each missing combination Z3 asks whether one accepted read from any included state could produce it, using the counter update extracted from IL. Plane adds possible successors until the set stops growing. It checks initialisation and preservation again, then asks which consumer obligations follow from the resulting relation. An added state can be an artefact of grouping many concrete states together. Only a replay establishes an observed discrepancy.

| Reader | Strongest accounting guarantee established |
| --- | --- |
| direct | Every count is exact |
| completionOnly | The count equals eight exactly when the slice is complete |
| finalise | Once the slice is complete the count is eight |
| catchUp | None of the three |

SingleCopy can use completionOnly. History needs direct. When the only example is a full copy, the solver still discovers that completionOnly can misreport partial progress. Two other schedules check the result after inference.

This is predicate abstraction over three hand-chosen comparisons. The harness uses the fixed slice, the 10 MiB reader limit and the signed counter model. Its compatibility list covers accounting alone. The existing selector continues to check the other obligations separately.

## Can the consumer supply the missing comparison?

Run `python3 fetch/composition/vocabulary.py` to reproduce the [generated predicates](stream/vocabulary-observed.json). The previous experiment supplied three comparisons and five possible states. This one starts with values in the reviewed IL.

The reader copies a span and stores a counter. Under the existing contiguous-copy model the sum of the span lengths gives coverage. SingleCopy calls Decide, which compares the first reported count with the payload length. Changing the outcome changes whether the caller receives bytes, so the analysis includes that length too.

Plane pairs the available values, generates equality tests and explores their truth assignments with the induction checker. Each bit in the report corresponds to one predicate in the listed order. Three tests give eight candidate assignments. Equality rules out three of them. The resulting guarantees agree with the hand-written experiment for all four readers.

EitherWay makes the same comparison but returns the bytes either way. Ignoring that branch leaves only coverage == count. The direct reader still proves exact progress. For completionOnly, a false bit now covers both harmless underreporting and premature completion. Plane loses the ability to distinguish them. This is a loss of precision in the analysis, not evidence of a new reader defect.

The decoder recognises a small family of IL operands, including either order of the equality test. The mapping from spans to coverage, the use of equality and the contract goals are supplied. This experiment varies the proof vocabulary independently of the existing selector.

## Which comparison should Plane add next?

Run `python3 fetch/composition/refine.py` for the [refinement trace](stream/refinement-observed.json). SingleCopy needs to know whether its first overlapping copy completed the slice. Start with one bit of information. Does the reported count equal the number of requested bytes copied?

For completionOnly the answer can be no. That single bit groups a reader reporting zero after copying one byte together with a reader reporting eight after copying one. Only the second would cause SingleCopy to publish prematurely.

Plane checks each possible discrepancy against the extracted update at the first overlapping read. At that point the counter must still be zero. Every prefix up to offset 4,092 fits within one read, so the solver can check reachability without guessing the preceding schedule. A feasible mismatch stops the search. The replay harness then looks for the same failure in the diagnostic samples.

For completionOnly neither mismatch is feasible. Plane tries the smallest subsets of unused comparisons that eliminate the current discrepancy from the inductive model.

| Comparison added | Possibilities remaining |
| --- | --- |
| coverage == count | Early or missed completion |
| count == length | Missed completion |
| coverage == length | Neither |

Removing the original comparison and repeating the proof still succeeds. The two completion tests suffice. The direct reader needed only the original comparison. The finalise reader reported eight after two bytes, while catchUp reported seven after eight. Those failures survived the concrete check.

This spike only refines the recognised first-copy decision on the fixed fixture. It checks a stronger all-step invariant before accepting a result. Exhausting the available comparisons without a proof or concrete first-copy discrepancy yields unknown. Greedy deletion makes no global minimality claim. The selector remains unchanged.

## Does a proof strategy transfer to another reader?

Run `python3 fetch/composition/strategies.py --learn` to reproduce the [two saved strategies](stream/strategies.json). Run it without arguments for the [transfer comparison](stream/transfer-observed.json). To rebuild the separate [target fixture](stream/pending-observed.json), run `sh fetch/composition/run.sh --strategies`.

The donors are direct and completionOnly. Each record associates a successful set of comparisons with the source binary digest, model, interval, consumer requirement and branch operands. The lookup excludes the target binary, matches scope and prefers readers branching on the same variables. Only recognised comparison names initialise the search. Plane extracts the target update and runs the induction and consumer checks again.

The fifth reader, pendingOne, reports one during partial progress and eight when complete. On the two-byte first overlap the old reader reported zero, the new one reports one and neither reports eight. The strategy learnt from completionOnly works here because SingleCopy needs only the completion decision. A separate bounded check rejects pendingOne for exact history.

| Target | Starting point | Distinct predicate sets checked | Refinement rounds including first attempt |
| --- | --- | ---: | ---: |
| pendingOne | Default | 7 | 3 |
| pendingOne | Retrieved completionOnly | 3 | 1 |
| pendingOne | Only direct available | 7 | 3 |
| direct | Default | 1 | 1 |
| direct | Retrieved completionOnly | 4 | 2 |

These counts include the attempts to remove redundant predicates. They measure search work, not elapsed time or total solver cost. Each run starts with the same full-copy schedule on its target. The less useful strategy on direct forced another refinement before Plane recovered the original exact-count comparison. The early and missed completion controls still produced counterexamples.

This tiny catalogue tests transfer within one eight-byte accounting model. The retrieval heuristic has one held-out reader. Selection and the wider composition checks are unchanged.

## Can the counter update predict which proof to try?

Run `sh fetch/composition/run.sh --predict` to rebuild the [three readers](stream/predict-readers.json). Run `python3 fetch/composition/predict.py` to repeat the [comparison](stream/predict-observed.json) on the saved builds. The strategy catalogue is unchanged.

We tested four starting rules for the same first-copy decision. Cold starts with exact progress. Guard uses the earlier branch-operand lookup. Dependency sums the coefficients of the previous count in each add/subtract path, accounting for cancellation modulo 2³². It starts with exact progress if any path depends on the old count. Step spends one Z3 query asking whether an accepted read could break the exact-progress invariant. If it could, the search tries the saved completion comparisons. Every route rechecks the target.

| Compiled reader | Cold | Guard | Dependency | Step |
| --- | ---: | ---: | ---: | ---: |
| Accumulate the overlap, with a redundant end check | 10 | 49 | 10 | 11 |
| Reconstruct progress from position | 10 | 10 | 29 | 11 |
| Report bytes remaining until complete, then the full count | 86 | 29 | 29 | 30 |
| Total solver calls | 106 | 88 | 68 | 52 |

Position and remaining both cancel the previous count. Only position maintains exact progress. That distinction explains why dependency alone misroutes position. The step check chose the cheaper starting point in all three cases, at one extra call each. The numbers include routing and predicate deletion checks. They exclude building, fixture generation, independent bounded checks and catalogue preparation. Queries differ in cost, so these counts establish no timing advantage.

This is a small comparison on deliberately constructed variants of the same eight-byte fixture. The step query uses the existing invariant and overlaps work done by the verifier. No hints bypass verification or change the production of evidence.

## Can the prediction discharge a proof obligation?

Run `python3 fetch/composition/reuse.py` to reproduce the [comparison](stream/reuse-observed.json) on the three saved readers. The previous predictor and the refinement search phrased preservation differently. To isolate reuse, this experiment asks the induction verifier's own step question during routing, then runs the same verification path twice, once repeating the query and once consuming its answer.

A successful prediction means Z3 found no permitted step that breaks exact progress. The verifier checks the initial state, verifies that each premise is satisfiable, checks the exit condition and looks for a disagreement with SingleCopy's completion test. Only the preservation query can use the prediction. The full SMT text, including the arithmetic model, interval and extracted update, must match. The answer lives for one use within one verification run.

| Target | Earlier step routing | Repeat induction step | Reuse induction step |
| --- | ---: | ---: | ---: |
| accumulate | 11 | 8 | 7 |
| position | 11 | 8 | 7 |
| remaining | 30 | 30 | 30 |
| Total solver calls | 52 | 46 | 44 |

Six calls were saved by taking a direct induction path. Two were saved by reuse itself. The remaining-bytes reader cannot establish exact progress and still needs refinement. A failed preservation check alone does not establish an observable failure.

These counts cover the first-copy accounting experiment on the saved eight-byte fixture. They exclude compilation, helper proofs and execution. No solver answer is persisted or transferred between readers.

## Which obligations can two readers share?

Run `python3 fetch/composition/shared_proofs.py` to reproduce the [local and shared runs](stream/shared-proofs-observed.json). Both runs ask whether three saved reader candidates meet SingleCopy's first-completion requirement. Each reader still has to establish that its own compiled update preserves the invariant.

Consider the initial state. If the offset and counter are both zero, does the counter equal the number of requested bytes covered? Nothing in that question mentions how a reader will update its counter. The same applies to the exit condition and the consequence of exact progress for SingleCopy. The premise of the induction step also stays the same across readers, even though its conclusion depends on the actual update.

| Reader | Local solver calls | Shared solver calls |
| --- | ---: | ---: |
| accumulate | 7 | 7 |
| position | 7 | 1 |
| remaining | 30 | 30 |
| Total | 44 | 38 |

The second exact reader reuses six answers. Three establish that the base, step and exit premises are satisfiable. Three rule out a violation of initialisation, final count and the consumer comparison. The one fresh query checks preservation with the second reader's own IL. Reversing the order moves the saving to the other exact reader. The remaining-bytes reader needs a different invariant and goes through refinement as before.

Answers live only for this comparison. The obligation label, expected answer and full SMT query must match, including model, bounds and assumptions. Inconclusive and unexpected results stay out of the cache. A faulty reader still fails its own preservation check after a good reader has populated the shared entries. These counts cover solver calls on saved evidence, with no timing claim.

## Can different counters share a weaker invariant?

Run `python3 fetch/composition/shared_refinement.py` to reproduce the [refinement comparison](stream/shared-refinement-observed.json). The first reader reports the remaining bytes during a partial copy. The second reports one. After copying two of eight bytes, their counters are six and one respectively. Both agree that the slice is incomplete. SingleCopy only needs that decision and a correct final count.

| Reader | Local solver calls | Shared solver calls | Outcome |
| --- | ---: | ---: | --- |
| remaining | 30 | 30 | Proved |
| pendingOne | 30 | 5 | Proved |
| finalise | 14 | 13 | Early completion |
| Total | 74 | 48 | Same decisions |

The first two readers reach the same abstract relations. For each of three predicate sets, Plane can reuse the initial-state checks, the step premise, three contract classifications and two abstract mismatch checks. A deletion trial drops the counter entirely, so its coverage-only preservation question also transfers. All five remaining solver queries contain the second reader's extracted update.

An abstract mismatch can be possible even when no execution produces it. Each reader still has to establish its own transitions and check any suspected first-copy failure against its own code. The faulty finalise reader shared only the initial-state premise. It still reported eight bytes after copying two.

Only definitive answers to identical questions are eligible. Classification questions can reuse either satisfiable or unsatisfiable results. The cache publishes each reader's entries after its search, so repetitions inside that search cannot inflate the measured cross-reader saving. The comparison uses the saved eight-byte fixtures and counts solver launches, including routing. It does not measure elapsed speed.

## Can equivalent predicate layouts share evidence?

Run `python3 fetch/composition/normalise_relations.py` to reproduce the [four-reader comparison](stream/normalisation-observed.json). The experiment changes the order of the comparisons and swaps the operands of each equality after the first reader. The compiled updates and selected predicates stay fixed.

Suppose the first comparison asks whether coverage equals length and the second asks whether the reported count equals length. An early report gives the bits 01. Swap the questions and the same observation becomes 10. Sorting the questions without moving their answers would turn an early report into a late one.

Plane orders the operands of each equality, sorts the comparisons and moves the corresponding bits in each state. It removes repeated states and puts the alternatives in a stable order before generating the solver query. The shared cache still requires identical query text including the arithmetic model and bounds.

| Predicate layout | Solver calls across four readers | Shared answers for pendingOne |
| --- | ---: | ---: |
| Same throughout | 61 | 25 |
| Reordered without normalisation | 83 | 3 |
| Reordered with normalisation | 61 | 25 |

The early and late controls still fail in their respective directions. The tests compare each of eight truth assignments across all 48 layouts of the three equalities. Z3 found no case where a rewrite changed the result. This covers permutations and equality symmetry within the supplied vocabulary. It does not establish equivalence between arbitrary formulas.

## When does an extra equality add information?

Run `python3 fetch/composition/semantic.py` for the [five-reader comparison](stream/semantic-observed.json). The first reader tracks whether coverage and the reported count each equal the requested length. The second also tracks whether coverage equals the count.

Suppose two bytes of an eight-byte slice have been copied. Reporting one and reporting two both mean incomplete. For a completion decision, the extra equality can disappear if the relation accepts both possibilities. For an exact history, accepting one would be wrong. Dropping the equality there changes the answer.

Three integers have five possible equality patterns. They may all agree, all differ, or agree in exactly one of three pairs. Plane evaluates the relation over those patterns and looks for the smallest set of comparisons that keeps every accepted pattern separate from every rejected pattern. A fixed ordering breaks ties. The resulting formula goes through the existing query cache with the same model and bounds.

| Reader | Structural normalisation | Equality-pattern normalisation |
| --- | ---: | ---: |
| remaining | 9 | 9 |
| pendingOne | 17 | 12 |
| finalise | 17 | 17 |
| catchUp | 19 | 19 |
| direct | 12 | 12 |
| Total solver calls | 74 | 69 |

The two completion relations became identical. The exact reader retained its count comparison. All five readers preserved their discovered states and guarantees. This experiment runs invariant discovery with fixed vocabularies, so its totals are separate from the four-reader refinement experiment above.

The tests ask Z3 to compare all 316 truth tables over the seven nonempty subsets of these comparisons, with three unconstrained integers. They reduce to 32 distinct relations. The reduction is specific to equality over three terms. It runs in the experiment and leaves the default selector unchanged. Counts exclude the Python reduction work and the separate equivalence tests.

## Can the consumer retrieve stronger guarantees?

Run `python3 fetch/composition/retrieve.py SingleCopy` for one consumer or `python3 fetch/composition/retrieve.py SingleCopy History` for a shared reader. With no arguments the script reproduces the [index and comparison](stream/retrieval-observed.json).

Each of the five possible equality patterns occupies one bit. A reader's mask includes every pattern its inductive relation allows. A consumer's mask includes the patterns its accounting requirement permits. A reader qualifies if all its allowed patterns fall inside the consumer's mask. A stronger guarantee rules out more patterns, so the smaller set can satisfy the larger request. Empty evidence never qualifies.

| Consumer | Accounting requirement | Matches out of eight |
| --- | --- | ---: |
| Download | Correct final count | 7 |
| SingleCopy | Correct completion decision and final count | 6 |
| History | Exact progress | 3 |
| SingleCopy and History | Intersection of their requirements | 3 |

For instance, SingleCopy admits the three exact readers as well as completionOnly, pendingOne and remaining. History rules out those last three. An unsupported consumer returns unknown, which is distinct from a recognised requirement with no matches.

The index builder checks the saved IL updates and uses the full three-comparison vocabulary for every reader. It groups the eight readers into four classes without consulting saved contract verdicts. The comparison then checks the matches against the independently bounded results. For the earlier transfer fixtures the interval comes from the shared recipe. Rebuilding the index invokes Z3. Once built, queries use the compiled parent projections and set inclusion alone.

The tests compare all 1,024 ordered class pairs with Z3, including the logical empty-set case that retrieval excludes. These are sufficient accounting guarantees for the eight-byte model. The first-copy query uses the stronger all-step completion invariant, so a reader could be missed if it reports the first copy correctly but later reports completion early. Candidate selection still needs the other recipe checks, including resources and runtime behaviour.

## Does it matter when the consumer looks?

Run `sh fetch/composition/run.sh --phases` to build the [ninth reader and replay both parents](stream/later-early.json). Run `python3 fetch/composition/phases.py SingleCopy` to query the saved fixtures. Add `History` to require both parents or omit arguments for the [nine-reader comparison](stream/phases-observed.json).

The original index combined every observation into one relation. Two readers, finalise and laterEarly, fall into the same class. Both can report completion early. Only finalise can do it on the first overlapping read.

The new fixture deliberately reports eight whenever a read starts at offset 4,093. The slice starts at 4,092, so this branch can only run after at least one byte has been copied. On other reads the reader reconstructs progress from the current position.

| Read sizes | Actual coverage | Reported history | SingleCopy |
| --- | --- | --- | --- |
| 6, 4094 | 8 | 8 | Returns bytes |
| 4093, 1, 1, 5 | 1, 2, 3, 8 | 1, 8, 3, 8 | Withholds |
| 4093, 6, 1 | 1, 7, 8 | 1, 8, 8 | Withholds |

The last schedule reproduces the bounded solver's counterexample to exact history. The compiled parents consumed the payload and diagnostic samples through the replay adapter. SingleCopy correctly withheld the split reads. History exposed the incorrect intermediate count.

The new index stores two masks. One summarises the first overlapping read, starting with a zero counter. The other covers the entire history as before. SingleCopy needs the completion comparison on the first mask and final delivery accounting on the second. History still requires exact counts throughout.

SingleCopy now retrieves seven of nine readers, up from six on the same corpus. History and the shared request still return three. All matches agree with the independent bounded checks. Lookup still needs no solver calls after indexing. The extra first-read checks run when building this experimental index for the fixed eight-byte interval.

## Can we tell which sample a caller uses?

Run `sh fetch/composition/run.sh --observations` to rebuild the [three C# callers](stream/Observations.cs.txt) and inspect their [compiled branches and outputs](stream/observations-il.json). Run `python3 fetch/composition/observations.py First Second` for a joint request or omit the names for the [comparison](stream/observations-results.json).

Each caller returns a payload only if a particular reported count equals the payload length. Plane recognises three compiled access patterns. First reads index zero. Second checks that the array has at least two entries before reading index one. Last subtracts one from the array length. The fixture always supplies a nonempty history. With only one entry, Second withholds the payload. An unguarded second access remains unresolved.

| Caller | Matching readers out of nine |
| --- | ---: |
| First | 7 |
| Second | 7 |
| Last | 8 |
| First and Second | 6 |

The two sets of seven differ. On a split of two bytes followed by six, finalise can report eight immediately. Its second decision is correct. On a split of one, one and six, laterEarly reports one, eight and eight. Its first decision is correct and its second is premature. Neither implementation satisfies both consumers.

Every match still requires a correct final count. The first decision uses the earlier first-overlap mask. For the second, Z3 checks the comparison at copy two whenever that copy exists, across one to eight overlapping copies. The last comparison follows from the final count. The index stores these results for subsequent lookups.

The compiled callers ran on recorded histories and a few synthetic controls. A separate test interpreted the extracted updates for all 128 ordered partitions of eight bytes with one prefix convention. That test covers the eight final-count candidates. The solver also considers other legal read boundaries. This recogniser is specific to the reviewed IL shapes and the eight-byte fixture.

### What if the second sample never arrives?

With a single count of eight, Second withholds the result and SecondOrFirst returns it. With two or more samples both consult the second count. The missing field in [the results](stream/observations-results.json) shows the compiled caller selected by each policy. The recogniser checks the fallback's body as well as the call to it.

Both callers admit the same seven readers. On a one-sample history the first count is the final count, which every admitted reader must already report correctly. A list of compatible readers alone would lose the distinction between the callers.
