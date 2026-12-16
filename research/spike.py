"""Frozen retrieval comparison. Run after indexing the pinned packing snapshot."""
import json, re, struct, math, subprocess, time, hashlib
from pathlib import Path
from embeddings import Cache, DIGEST

def load(path):
    return json.loads(Path(path).read_text())

def documents(cards):
    fields = {k:[] for k in ('name','assert','full','observe')}
    for c in cards:
        name = re.sub(r'([a-z])([A-Z])',r'\1 \2',c['Test'].split('.')[-1][:-2])
        for field,texts in [('name',[name]),('assert',[name+'. '+' '.join(c['Assertions'])]),
                            ('full',[c['Source']]),('observe',[o['Text'] for o in c['Observations']] or [name])]:
            fields[field].extend((c['Test'],'title: none | text: '+t) for t in texts)
    return fields

def unit(blob):
    vec = struct.unpack('<768f',blob)
    norm = math.hypot(*vec)
    return [v/norm for v in vec]

def rank(q,rows):
    scores = {}
    for name,v in rows:
        scores[name] = max(scores.get(name,-math.inf),sum(x*y for x,y in zip(q,v)))
    return sorted(scores,key=lambda k:(-scores[k],k))

def symbols(order,lookup):
    targets = {}
    for name in order:
        for path in sorted(lookup[name]['Paths'],key=lambda p:p['Via']!='test'):
            targets.setdefault(path['Target'],name)
    return list(targets)

def measure(order,lookup,label):
    candidates = symbols(order,lookup)
    def position(items,valid):
        return next((i for i,x in enumerate(items,1) if x in valid or x.split('(')[0] in valid),None)
    return dict(testRank=position(order,label['tests']),symbolRank=position(candidates,label['symbols']),
                tests=order,symbols=candidates,decision='unassessed')

def main():
    for line in Path('frozen.sha256').read_text().splitlines():
        digest,file = line.split()
        if hashlib.sha256(Path(file).read_bytes()).hexdigest()!=digest:
            raise ValueError('Changed frozen input '+file)
    cards = load('spike.index.json')
    assert len(cards)==49
    if not __debug__:
        raise RuntimeError('Do not disable assertions')
    lookup = {c['Test']:c for c in cards}
    prompts,labels = load('requests.json'),load('labels.json')
    assert len(prompts)==len(labels)==12
    prompts.append('can the caller corrupt the plan by editing its arrays afterwards')
    sample = next(c for c in cards if 'ProblemCopies' in c['Test'])
    labels.append(dict(status='dev',tests=[sample['Test']],symbols=[sample['Paths'][0]['Target']]))
    cache = Cache()
    start = time.perf_counter()
    questions = [unit(v) for v in cache.encode(['task: search result | query: '+q for q in prompts])]
    out = dict(model=DIGEST,queryEmbeddingSeconds=time.perf_counter()-start,
               fallback=[c['Test'] for c in cards if not c['Observations']],arms={})
    for field,docs in {'lexical':[],**documents(cards)}.items():
        start = time.perf_counter()
        vectors = cache.encode([t for _,t in docs])
        rows = [(d[0],unit(v)) for d,v in zip(docs,vectors)]
        indexed = time.perf_counter()
        if field=='lexical':
            orders = [json.loads(subprocess.check_output(['dotnet','bin/Release/net10.0/Plane.dll','rank',
                      'spike.index.json',q])) for q in prompts]
        else:
            orders = [rank(q,rows) for q in questions]
        elapsed = time.perf_counter()-indexed
        results = [measure(o,lookup,l) for o,l in zip(orders,labels)]
        out['arms'][field] = dict(indexSeconds=indexed-start,searchSeconds=elapsed,results=results)
        print(field,'times',round(indexed-start,3),round(elapsed,3))
        print('test/symbol ranks, last is dev',[(r['testRank'],r['symbolRank']) for r,l in zip(results,labels)
              if l['status'] in ('supported','dev')])
    out['misses'] = cache.misses
    Path('rankings.json').write_text(json.dumps(out,indent=2)+'\n')
    print('cache misses',cache.misses)
    print('Top-three supported symbol hits by request number')
    for arm,run in out['arms'].items():
        print(arm,[i for i,(label,row) in enumerate(zip(labels,run['results']),1)
                   if label['status']=='supported' and (row['symbolRank'] or math.inf)<=3])

if __name__=='__main__':
    main()
