"""Exploratory benchmark. Uses the local Ollama service only."""
import json, math, re, sys
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request

# Test prefix, illustrative retrieval request, manually reviewed property description.
cases = [
 ('TwoCubes','adjacent solids','Face contact is allowed. Placing both cubes at identical coordinates creates a conflict.'),
 ('AStaleGroup','avoid leaving a reservation behind when one member loses their place','After a competing hold, a failed group hold leaves capacity available and no blocks for the other technician.'),
 ('StagesRelease','can a beautician see someone else while nail polish sets','During drying the technician can take a consultation and must return for the later stage.'),
 ('SearchIncludes','prevent appointments overrunning closing because of cleanup','A 45 minute treatment with reset cannot fit a 45 minute window. Shortening the requested service raises an error.'),
 ('ProblemCopies','can the caller corrupt the plan by editing its arrays afterwards','After input mutation the problem still reports three combined demand units and utility eight.'),
 ('FriendsHave','reserve simultaneous visits together','Two services have the same start and a single hold makes both unavailable.'),
 ('EnoughTotal','is spare cubic capacity sufficient to load a shipment','Two required square bases cannot be arranged in a three by three footprint even when total volume fits.'),
 ('ExpiryEquality','can a provisional booking be finalised at the exact timeout','Confirmation fails at expiry. A fresh confirmed booking consumes capacity until cancellation.')]
cards = json.loads(Path(sys.argv[1]).read_text())
def pick(prefix):
    i, = [i for i,c in enumerate(cards) if c['Test'].split('.')[-1].startswith(prefix)]
    return i

model = 'embeddinggemma:latest'
http = build_opener(ProxyHandler({}))
api = 'http://127.0.0.1:11434/api/'
with http.open(api+'tags') as response:
    print(model, next(m['digest'] for m in json.load(response)['models'] if m['name']==model))
def embed(texts):
    result = []
    for i in range(0,len(texts),8):
        data = json.dumps(dict(model=model,input=texts[i:i+8],truncate=False)).encode()
        with http.open(Request(api+'embed',data,{'Content-Type':'application/json'}),timeout=180) as r:
            result.extend(json.load(r)['embeddings'])
    assert len(result)==len(texts)
    return result
def similarity(x,y):
    return sum(a*b for a,b in zip(x,y))/(math.hypot(*x)*math.hypot(*y))
names = [re.sub(r'([a-z])([A-Z])',r'\1 \2',c['Test'].split('.')[-1][:-2]) for c in cards]
if len(sys.argv)>2:
    query, = embed(['task: search result | query: '+' '.join(sys.argv[2:])])
    vectors = embed(['title: none | text: '+n for n in names])
    for i in sorted(range(len(cards)),key=lambda i:-similarity(query,vectors[i]))[:5]:
        print(round(similarity(query,vectors[i]),4),cards[i]['Test'],cards[i]['Location'])
    sys.exit(0)
subset = [pick(p) for p,_,_ in cases]
queries = embed(['task: search result | query: '+q for _,q,_ in cases])
def evaluate(label, docs, ids):
    vectors = embed(docs)
    ranks = []
    for target,q in zip(subset,queries):
        order = sorted(zip(ids,vectors),key=lambda row:-similarity(q,row[1]))
        ranks.append([i for i,_ in order].index(target)+1)
    print(label,len(ids),'ranks',ranks,'top1',ranks.count(1),'top3',sum(r<=3 for r in ranks),'MRR',round(sum(1/r for r in ranks)/len(ranks),3))
for ids in (list(range(len(cards))),subset):
    evaluate('names',['title: none | text: '+names[i] for i in ids],ids)
    evaluate('names+assertions',['title: none | text: '+names[i]+'. '+' '.join(cards[i]['Assertions']) for i in ids],ids)
evaluate('names+property',['title: none | text: '+names[i]+'. '+p for i,(_,_,p) in zip(subset,cases)],subset)
# Opposite requirements for the same operation. Which claim scores higher?
claims = embed(['title: Box collision | text: Shared faces '+s+' as overlap.' for s in ['count','do not count']])
for s in ('allow','reject'):
    q, = embed(['task: search result | query: '+s+' boxes that just touch'])
    print(s,'[inclusive, strict]',[round(similarity(q,v),4) for v in claims])

    required_inclusive = s == 'reject'
    selected = [i for i, inclusive in enumerate([True,False]) if inclusive == required_inclusive]
    assert selected == ([1] if s == 'allow' else [0])
    print('  after explicit contract filter:',selected)
