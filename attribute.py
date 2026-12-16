"""Keep test retrieval fixed. Change only the order of declarations inside each test."""
from embeddings import Cache
from spike import load, rank, unit, documents, symbols
from pathlib import Path
import hashlib, json, sys

def reorder(order,lookup):
    targets={}
    for test in order:
        c=lookup[test]
        for lead in c['Leads']:
            if lead['Target']:
                targets.setdefault(lead['Target'],dict(test=test,line=lead['Line'],via=lead['Steps']))
        for target in symbols([test],lookup):
            targets.setdefault(target,dict(test=test,line=None,via=['source order fallback']))
    return targets

def run():
    for row in Path('fresh.sha256').read_text().splitlines():
        digest,path=row.split()
        if hashlib.sha256(Path(path).read_bytes()).hexdigest()!=digest:
            raise ValueError(path)
    cards=load('spike.index.json')
    lookup={c['Test']:c for c in cards}
    cache=Cache('attribute.sqlite')
    docs=documents(cards)['assert']
    vectors=[(name,unit(v)) for (name,_),v in zip(docs,cache.encode([t for _,t in docs]))]
    prompts=load('fresh.json')
    labels=load('fresh_labels.json')
    assert len(prompts)==len(labels)==10
    qs=cache.encode(['task: search result | query: '+p for p in prompts])
    results=[]
    for i,(q,l) in enumerate(zip(qs,labels),1):
        order=rank(unit(q),vectors)
        old=symbols(order,lookup)
        new=reorder(order,lookup)
        assert set(old)==set(new)
        def pos(xs,valid):
            return next((n for n,x in enumerate(xs,1) if x in valid or x.split('(')[0] in valid),None)
        result=dict(request=i,test=pos(order,l['tests']),before=pos(old,l['symbols']),after=pos(new,l['symbols']))
        print(result)
        results.append(dict(**result,baseline=old[:3],proposed=[dict(symbol=t,**new[t]) for t in list(new)[:3]]))
    for prefix in ('RotaAssignments','ProblemCopies'):
        test=next(k for k in lookup if prefix in k)
        target=next(iter(reorder([test],lookup)))
        print(prefix,target.split('(')[0])
        assert ('RotaSpace.FindBest' if prefix=='RotaAssignments' else 'PackingProblem.PackingProblem') in target
    Path('attribution.json').write_text(json.dumps(results,indent=2)+'\n')

if __name__=='__main__':
    run()
