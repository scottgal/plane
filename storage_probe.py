"""Local Apple Silicon comparison on the vector cache. No downloads or cache writes."""
import hashlib
import json
import sqlite3
import statistics
import tempfile
from contextlib import closing
from pathlib import Path
from time import perf_counter_ns

from embeddings import DIGEST

PACKAGES = Path.home() / ".nuget/packages"
K = 10
ENGINES = {
    "exact": (
        "sqlite-vec/0.1.7-alpha.2.1/runtimes/osx-arm64/native/vec0.dylib",
        "sqlite3_vec_init",
        "vec0(vector float[768] distance_metric=cosine, chunk_size=128)",
        "SELECT rowid FROM idx WHERE vector MATCH ? AND k=? ORDER BY distance",
    ),
    "hnsw": (
        "mostlylucid.sqlite.vector/0.3.1-preview.1/runtimes/osx-arm64/native/libsqlite_vector_rs.dylib",
        "sqlite3_sqlitevectorrs_init",
        "vector(dim=768,type=float4,metric=cosine,mode=hnsw,m=16,ef_construction=200,ef_search=100)",
        "SELECT rowid FROM idx WHERE knn_match(distance,?) LIMIT ?",
    ),
}


def connect(path, library, entrypoint):
    db = sqlite3.connect(path)
    db.enable_load_extension(True)
    try:
        db.load_extension(str(PACKAGES / library), entrypoint=entrypoint)
    finally:
        db.enable_load_extension(False)
    return db


def probe(path, engine, rows, queries):
    library, entrypoint, schema, query = ENGINES[engine]
    with closing(connect(path, library, entrypoint)) as db:
        start = perf_counter_ns()
        with db:
            db.execute("BEGIN")
            db.execute(f"CREATE VIRTUAL TABLE idx USING {schema}")
            db.executemany("INSERT INTO idx(rowid,vector) VALUES (?,?)", rows)
    build_ms = (perf_counter_ns() - start) / 1e6

    samples = []
    neighbors = {}
    with closing(connect(path, library, entrypoint)) as db:
        for iteration in range(11):
            for key, data in enumerate(queries):
                start = perf_counter_ns()
                hits = db.execute(query, (data, K)).fetchall()
                if iteration:
                    samples.append((perf_counter_ns() - start) / 1000)
                ids = [i for i, in hits]
                if len(set(ids)) != K:
                    raise ValueError(f"{engine} failed to return {K} unique neighbors")
                neighbors[key] = set(ids)
    print(engine, path.stat().st_size, "bytes", round(build_ms, 2), "ms build",
          round(statistics.median(samples), 2), "us p50",
          round(statistics.quantiles(samples, n=100)[94], 2), "us p95")
    return neighbors


def main():
    prompts = json.loads(Path("requests.json").read_text())
    prompts.append("can the caller corrupt the plan by editing its arrays afterwards")
    with closing(sqlite3.connect("file:spike.sqlite?mode=ro", uri=True)) as db:
        cache = dict(db.execute("SELECT id,data FROM vectors ORDER BY id"))
    queries = [cache.pop(hashlib.sha256((DIGEST + "\0task: search result | query: " + q).encode()).hexdigest())
               for q in prompts]
    rows = list(enumerate(cache.values(), 1))
    if len(rows) < K or any(len(blob) != 3072 for blob in [*cache.values(), *queries]):
        raise ValueError("Expected at least ten 768-dimensional float32 documents")
    print(sqlite3.sqlite_version, len(rows), "documents", len(queries), "queries",
          hashlib.sha256(b"".join(cache.values())).hexdigest())
    with tempfile.TemporaryDirectory() as tmp:
        exact, ann = [probe(Path(tmp) / name, name, rows, queries) for name in ENGINES]
    print("recall@10", sum(len(exact[i] & ann[i]) for i in exact) / (len(queries) * K))


if __name__ == "__main__":
    main()
