# Search the owner's repositories

From the Plane directory use a signed-in GitHub CLI, Python with SQLite FTS5 and .NET 10.

```sh
dotnet build Plane.csproj -c Release
python3 corpus/snapshot.py
python3 corpus/index.py
python3 corpus/check.py
```

Snapshot pins one default-branch commit per repository owned by the current GitHub account, including private repositories, archived projects and forks. Empty repositories get an inventory row. A sibling checkout can supply the pinned Git objects. Otherwise the script fetches a shallow bare snapshot. No project from the corpus is checked out, restored, built or executed. Uncommitted changes, other branches, submodule contents and LFS payloads are outside the snapshot.

Keep `~/.plane` private. It holds the manifest, bare caches and the searchable database. The index contains identifiers from private code. Searches run locally and results can include private projects. Refresh by rerunning the commands. The old database remains available until the replacement passes its FTS integrity check. If the manifest changes, rebuild before inspecting the new snapshot.

## Find candidates

```sh
python3 corpus/index.py FetchAsync --repo lucidrag
python3 corpus/index.py ReadContentWithLimitAsync --kind method
python3 corpus/index.py "read async to array" --kind method
python3 corpus/index.py "stream" --kind file --count 5
python3 corpus/readers.py
```

Every path has a file entry. The source extensions in index.py also get keyword search up to 2 MB. C# method declarations and Python functions get separate entries. Default search targets likely tests from attributes or Python naming. Search splits identifiers into terms and requires all query terms. A match can come from the title, a call or a check. A fixture copied into several repositories counts several times.

This is a first pass for finding source worth investigating. Calls are syntax, with no overload or symbol resolution. Test attributes and assertion names give leads. A discovered test may be skipped, broken or testing a different path. Use Plane's project-level analysis and a separate trusted test run to establish stronger evidence.

The reader comparison retrieves methods by call vocabulary and title, loads the exact Git blob, then asks Plane to recognise its streaming loop. Unknown and analysis errors remain distinct. A parameterised bound, for example, needs a different contract from a constant one.

## A limit belongs to a call

Run the focused tests after building Plane. The scan needs the local index and Z3.

```sh
python3 corpus/check_binding.py
python3 corpus/readers.py > ~/.plane/readers.jsonl
python3 corpus/bind.py < ~/.plane/readers.jsonl > ~/.plane/bound.jsonl
```

The first scan found three LucidView methods with the same loop shape. Each allocates 16 KiB, accumulates actual bytes read and throws before writing a chunk that would exceed its second argument. The [recogniser](../ParameterReader.cs) keeps that parameter symbolic. Roslyn resolves the argument by parameter identity, including reordered named arguments. Each bound belongs to the individual call site.

| Observed caller | Maximum response | Compared with the 10 MiB recipe |
|---|---:|---|
| Two image cache copies | 10 MiB | Same arithmetic limit, different chunk bound |
| Markdown viewer | 2 MiB | Rejects a one-byte read after 2,097,152 bytes |

The copies are related. The Markdown call was in the branch parsed with FULL undefined. A single-file scan sees only active, unqualified direct calls in that file. It cannot establish which build ran in production. Dynamic, unresolved and out-of-domain limits stay unbound. Empty call lists give no permission to guess a default.

The [binder](bind.py) substitutes each suitable constant into the existing [Z3 transition check](../web/prove.py). A match covers the counter update and size decision under the model's assumptions. Chunk width is compared separately. A 16 KiB maximum does not demonstrate a failure on 8 KiB input. Neither check establishes exception translation, byte publication or suitability of the whole implementation. The reported one-byte witness for unequal accumulating bounds is constructed from the smaller limit. We do not execute the indexed code.
