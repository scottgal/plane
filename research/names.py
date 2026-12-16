"""Exploratory paired comparison. Only change the local identifier tokens."""
from spike import unit,load,rank,measure,Cache
import json

cards=load('spike.index.json')
lookup={c['Test']:c for c in cards}
example=next(c['Normalised'] for c in cards if 'ProblemCopies' in c['Test'])
assert 'demands' in example['Original'] and 'demands' not in example['Slots']
assert 'v0 [ 0 ] = new ( Cpu , 100 )' in example['Slots']
assert 'Assert . Equal' in example['Slots'] and 'PackingProblem' in example['Slots']
cache=Cache('names.sqlite')
fields={}
for key in ('Original','Slots'):
    encoded=cache.encode(['title: none | text: '+c['Normalised'][key] for c in cards])
    fields[key]=[(c['Test'],unit(b)) for c,b in zip(cards,encoded)]
for prompts,labels in [('requests.json','labels.json'),('fresh.json','fresh_labels.json')]:
    qs=cache.encode(['task: search result | query: '+q for q in load(prompts)])
    for key,docs in fields.items():
        rows=[measure(rank(unit(q),docs),lookup,l) for q,l in zip(qs,load(labels)) if l['status']=='supported']
        print(prompts,key)
        for col in ['testRank','symbolRank']:
            print(col,sum((r[col] or 999)<=3 for r in rows),[r[col] for r in rows])
