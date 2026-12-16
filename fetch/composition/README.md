# Can two correct components publish the wrong file?

Yes. In the [recorded experiment](observed.json) the caller ignored a single Boolean. The size guard rejected an oversized download. The release predicate correctly evaluated the arguments it received. The client still replaced a good file with a partial download.

This is a small application of [assume-guarantee reasoning](https://ntrs.nasa.gov/api/citations/20220009652/downloads/CoCoSIm_tutorial.pdf#page=11). Each child supplies a guarantee under specified assumptions. The parent must establish those assumptions, verify the connections and show that the guarantees imply its own requirement.

## What gets checked?

* The four [existing leaf proofs](../Proof.cs.txt) cover the bounded addition decision and the publication predicate.
* ReaderDomain and ReaderStep check the buffer width against the guard's input domain and preservation of the count bound on an accepted step. The count starts at zero.
* Publication checks the compiled adapter against the intended release rule in both directions. Accepting nothing would satisfy a safety-only check.
* FromContracts considers the last positive read, followed by EOF on acceptance. It assumes the child summaries and proves the expected decision against a widened total. It sees no child implementation. Oversize independently exercises the guard and adapter together with unknown length and no digest pin.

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

## Scope and replay

The adapter, proof obligations and dependency graph are hand-written for the HTTP 200 path. This experiment assumes the stream honours the requested width, count reflects successful writes, rejection returns incomplete, and the caller passes truthful state to the adapter and follows its decision. The runtime probes exercise those assumptions on selected paths. We have no general proof of the async loop, digest computation, file replacement, exceptions, concurrency, cache or native executable.

Run from Plane's root with the .NET 10 tool host, .NET 11 SDK, Python 3 and access to DotNetProve 0.1.6.

```sh
sh fetch/composition/run.sh
python3 fetch/composition/test_composition.py
```

The experiment expects the three negative controls to fail their specified obligations. Each build runs in a temporary directory. The checked-in client stays unchanged.
