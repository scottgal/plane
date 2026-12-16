# Can Khloe reuse a reader with a different limit?

The [corpus search](../corpus/README.md#a-limit-belongs-to-a-call) found a Markdown reader whose caller supplies 2 MiB. Its implementation accepts a parameter. Could we bind the 10 MiB publication recipe instead and narrow the reads from 16 KiB to 8 KiB?

Run `sh khloe/stream.sh` from Plane's root with the local corpus snapshot, .NET 10 and Z3. The [replay](project_reader.py) expects LucidView revision c4eb74097943326ebfa4507a6cec905933a5d6d7, MarkdownViewer/Views/MainWindow.FileOperations.cs, lines 888–904. It checks the pinned blob and both reviewed source hashes before compilation. It needs access to the original Git object. Generated source stays local.

## What changed

[Khloe](Specialise.cs) reuses Plane's Roslyn recogniser. Within that exact loop it replaces the allocation width, binds the limit and changes the size rejection to a private null result. The wrapper translates null to false. Empty input yields an empty array and true. No catch by type or message is required. This matters when the input itself throws the same InvalidOperationException with the same text as the original size check.

The helper exits its stream disposal scope before the wrapper appends anything. A disposal failure therefore leaves prior output intact. The probe assumes successful output writes and an input whose ownership permits disposal.

## Isolate each decision

1. Change the binding. The original at 2 MiB rejects 2,097,153 bytes. The specialised recipe accepts them.
2. Change the rejection signal. Compare the original at 10 MiB with the 16 KiB projection. In the harness the original size exception counts as rejection. Injected errors are identified by object identity first. The same-width runs must agree on result, consumption and call count.
3. Change the width. Compare the 8 KiB projection with the same independent byte and signal expectations. Check exact bytes, prior output, disposal, early publication and reads after crossing the limit.

[All 80 cases](StreamChecks.cs.txt) passed across the three implementations. They cover ten lengths, two read splits and four fault modes. This is a bounded experiment. The source has no timeouts or cancellation in this fixture.

## A counterexample to general equivalence

On the oversized fixture the wide reader consumes 10,502,144 bytes. The narrow reader consumes 10,493,952. Both reject. A caller observing bytes consumed can already distinguish them.

Now throw on read 642. The wide reader has rejected on read 641. The narrow reader has consumed 5,251,072 bytes when the fault arrives. It propagates the exception. Even the public signal differs.

The recipe describes publication and signals given a sequence of chunks. It does not say whether the source supplies equivalent observations under different read sizes. Record that assumption separately before reusing any evidence about changing width. The Z3 partition check covers the decision model only.
