"""Local, content-addressed float32 cache. No model downloads."""
import hashlib, json, sqlite3, struct
from urllib.request import build_opener, ProxyHandler, Request

MODEL = 'embeddinggemma:latest'
DIGEST = '85462619ee721b466c5927d109d4cb765861907d5417b9109caebc4e614679f1'
API = 'http://127.0.0.1:11434/api/'
HTTP = build_opener(ProxyHandler({}))

class Cache:
    def __init__(self, path='spike.sqlite'):
        self.db = sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS vectors(id TEXT PRIMARY KEY, data BLOB NOT NULL)')
        self.misses = 0
        self.checked = False

    def encode(self, texts):
        pairs = [(hashlib.sha256((DIGEST+'\0'+t).encode()).hexdigest(),t) for t in texts]
        hits = {}
        for key,_ in pairs:
            row = self.db.execute('SELECT data FROM vectors WHERE id=?',(key,)).fetchone()
            if row:
                hits[key] = row[0]
        missing = list({k:t for k,t in pairs if k not in hits}.items())
        if missing and not self.checked:
            with HTTP.open(API+'tags',timeout=10) as r:
                if not any(m['name']==MODEL and m['digest']==DIGEST for m in json.load(r)['models']):
                    raise RuntimeError('Expected pinned local EmbeddingGemma model')
            self.checked = True
        for i in range(0,len(missing),8):
            batch = missing[i:i+8]
            payload = dict(model=MODEL,input=[t for _,t in batch],truncate=False)
            req = Request(API+'embed',json.dumps(payload).encode(),{'Content-Type':'application/json'})
            with HTTP.open(req,timeout=180) as r:
                vectors = json.load(r)['embeddings']
            if len(vectors)!=len(batch):
                raise ValueError('Incomplete embedding batch')
            with self.db:
                for (key,_),v in zip(batch,vectors):
                    hits[key] = struct.pack('<768f',*v)
                    self.db.execute('INSERT OR IGNORE INTO vectors VALUES (?,?)',(key,hits[key]))
                    self.misses += 1
        return [hits[k] for k,_ in pairs]
