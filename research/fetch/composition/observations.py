"""Recover the observation position from a compiled completion decision."""
import json
from pathlib import Path
import subprocess
import sys

from parents import compile_source
from contracts import check
from parents import infer
from phases import index_readers
from retrieve import BOUNDS, REQUIREMENTS, SOURCE, covers, fixtures


def build(root,sdk):
    dll,methods = compile_source(root,sdk,'Observations',(SOURCE/'Observations.cs.txt').read_text())
    samples = ['8','1,8','1,8,3,8','1,2,8','8,8','1,2,7']
    samples.extend(','.join(str(s['counter']) for s in r['steps'])
                   for row in readers().values() for r in row['replays'])
    samples = sorted(set(samples))
    outputs = subprocess.check_output([sdk,dll],input='\n'.join(samples)+'\n',text=True,timeout=20)
    if len(outputs.splitlines()) != len(samples):
        raise ValueError('Missing observation')
    return dict(methods=methods,outputs=dict(zip(samples,outputs.splitlines())))


COUNTS = ['ldarg.0','ldfld int32[] Reading::Counts']
LENGTH = ['ldarg.0','ldfld uint8[] Reading::Data','ldlen','conv.i4']
GUARD = COUNTS+['ldlen','conv.i4','ldc.i4.2','bge.s #8','ldnull','ret']
LOADS = {
    'first': COUNTS+['ldc.i4.0','ldelem.i4'],
    'second': GUARD+COUNTS+['ldc.i4.1','ldelem.i4'],
    'last': COUNTS+['dup','ldlen','conv.i4','ldc.i4.1','sub','ldelem.i4'],
}


def matches(body,loads):
    prefix = loads+LENGTH
    tail = [f'beq.s #{len(prefix)+3}','ldnull','ret','ldarg.0',
            'call class Reading Parents::Payload(class Reading)','ret']
    return body == prefix+tail


def observation(methods,entry):
    if infer(methods,'Payload')['required'] != 'finalOutput':
        return None
    for kind,loads in LOADS.items():
        if matches(methods.get(entry),loads):
            return kind
    fallback = GUARD[:5]+['bge.s #9','ldarg.0','call class Reading Parents::First(class Reading)','ret']
    if (matches(methods.get(entry),fallback+COUNTS+['ldc.i4.1','ldelem.i4'])
            and matches(methods.get('First'),LOADS['first'])):
        return 'secondOrFirst'
    return None


def readers():
    rows,_ = fixtures()
    rows['laterEarly'] = json.loads((SOURCE/'later-early.json').read_text())
    return rows


def index(rows):
    result = {}
    for (first,history),names in index_readers(rows).items():
        # Every consumer still needs correct final accounting. For the last
        # sample this is the entire comparison on a completed read.
        if not covers(history,REQUIREMENTS['finalOutput']):
            continue
        for name in names:
            supported = ['last']
            if covers(first,REQUIREMENTS['firstComplete']):
                supported.append('first')
            # A single overlap takes the guarded return. For two or more,
            # check the second counter against coverage at that exact point.
            proof = check(rows[name]['copySite'],BOUNDS,'secondComplete')
            if proof['status'] == 'proved':
                supported.append('second')
            result[name] = dict(supported=supported,second=proof)
    return result


def select(catalog,methods,missing):
    kind = {'withhold':'second','useFirst':'secondOrFirst'}.get(missing)
    if kind is None:
        return {}
    return {entry:lookup(catalog,methods,[entry]) for entry in methods
            if observation(methods,entry) == kind}


def lookup(catalog,methods,entries):
    positions = {observation(methods,entry) for entry in entries}
    if not positions or None in positions:
        return dict(status='unknown',matches=[])
    # With a single sample the first is also the last. All indexed readers
    # already meet the final-count requirement.
    required = {'second' if p == 'secondOrFirst' else p for p in positions}
    return dict(status='resolved',positions=sorted(positions),
                matches=sorted(n for n,v in catalog.items() if required.issubset(v['supported'])))


def experiment(catalog,methods):
    requests = [['First'],['Second'],['Last'],['First','Second']]
    return dict(queries={'+'.join(q):lookup(catalog,methods,q) for q in requests},
                missing={m:select(catalog,methods,m) for m in ('withhold','useFirst')},
                secondChecks={n:v['second'] for n,v in catalog.items()})


if __name__ == '__main__':
    if sys.argv[1:2] == ['--build']:
        result = build(Path(sys.argv[2]),sys.argv[3])
    else:
        methods = json.loads((SOURCE/'observations-il.json').read_text())['methods']
        catalog = index(readers())
        result = lookup(catalog,methods,sys.argv[1:]) if sys.argv[1:] else experiment(catalog,methods)
    print(json.dumps(result,indent=2))
