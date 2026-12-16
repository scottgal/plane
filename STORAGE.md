# SQLite vector storage probe

Keep exact cosine search as the reference at this scale. HNSW saved 115 µs per
warm lookup but added 152 KiB and took about six times as long to build.

| Engine | DB bytes | Build ms | Warm p50 µs | Warm p95 µs | Recall@10 |
| --- | ---: | ---: | ---: | ---: | ---: |
| sqlite-vec 0.1.7-alpha.2.1 | 819,200 | 2.74 | 173.50 | 185.56 | reference |
| Mostlylucid.Sqlite.Vector 0.3.1-preview.1 | 974,848 | 16.20 | 58.50 | 62.88 | 130/130 |

Run `/opt/homebrew/bin/python3.14 -B storage_probe.py` after populating a fresh
`spike.sqlite`. The probe reads the cache without writing, holds out the 13
question vectors and pools the remaining 233 unique 768-dimensional float32
documents across representations. Stale cache entries would change the pool.
Recall measures top-ten ID overlap with exact search, independent of relevance
judgments. Thirteen queries cannot establish a recall guarantee.

These are medians of three runs on macOS arm64 with SQLite 3.53.4 and cached
NuGet libraries. Each temporary database includes vectors and integer row IDs,
excluding the common hash mapping. Build covers creation, bulk commit and close.
After reopening, one warm-up pass precedes ten timed passes including Python
execution and ID fetching. Embedding, joins, memory and cold starts are excluded.

Exact uses 128-row chunks. HNSW follows Mostlylucid.Relevance.Sqlite's SqliteHnsw
and SqliteVectorOptions defaults (M=16, ef_construction=200, ef_search=100).
The preview extension persists its graph lazily and recommends a single live
connection per table. Recheck recall and memory on a larger workload before adoption.
