"""Transfer a predicate choice between readers. Always verify the target."""
import json
from pathlib import Path
import sys

from copy_site import BASELINE, normalise
from contracts import check, inspect_copy, prove
from induction import SOURCE
from parents import infer
from refine import refine
from streaming import compile_reader, replay_plan


def build(root,sdk,core,variant='pendingOne',*,extra_plans=()):
    recipe = json.loads((SOURCE/'contracts.json').read_text())
    work = root/variant
    cmd,binary = compile_reader(work,sdk,'Streamed',recipe,mutation=variant)
    twin,probe = compile_reader(root/(variant+'Probe'),sdk,'Streamed',recipe,mutation=variant,observe=True)
    site = inspect_copy(root,cmd[-1])
    proofs = prove(root,cmd[-1],core)
    replays = []
    for i,plan in enumerate([[6,4094],[4093,7],[4094,6],*extra_plans]):
        trial = replay_plan(work,cmd,recipe,plan,i)
        observed = replay_plan(work,twin,recipe,plan,f'probe-{i}',observe=True)
        steps = observed.pop('steps')
        if trial != observed or trial['expected'] != trial['actual']:
            raise ValueError('Mismatched diagnostic twin')
        replays.append(dict(**trial,steps=steps))
    return dict(binary=binary,probeBinary=probe,copySite=site,proofs=proofs,replays=replays,
                contracts={key:check(site,recipe['range'],key) for key in recipe['contracts']})


def guard_inputs(site):
    _,paths = normalise(site.get('listing',BASELINE.read_text()))
    return sorted({key.split()[0] for key in paths if key != 'direct'})


def scope(methods,entry,bounds):
    return dict(model='reader-i32-v1',bounds=bounds,required=infer(methods,entry)['required'])


def learn(report):
    children = report['children']
    records = []
    for row in children['candidates'].values():
        sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]
        bounds = children['recipe']['range']
        result = refine(row['copySite'],report['methods'],'SingleCopy',bounds,sample)
        if result['status'] == 'proved':
            records.append(dict(scope=scope(report['methods'],'SingleCopy',bounds),
                                source=row['binary'],guards=guard_inputs(row['copySite']),
                                predicates=result['retained']))
    return records


def attempt(records,row,methods,entry,bounds,*,common=None):
    key = scope(methods,entry,bounds)
    sample, = [r for r in row['replays'] if r['plan'] == [6,4094]]
    site = row['copySite']
    try:
        guards = guard_inputs(site)
    except (ValueError,IndexError,TypeError,KeyError,AttributeError):
        return dict(status='unknown')
    matches = [r for r in records if r['scope'] == key and r['source'] != row['binary']]
    # A shared branch operand is only a ranking hint.
    best = min(matches,key=lambda r:(r['guards'] != guards,len(r['predicates']),r['source']),
               default=None)
    stats = dict(analyses=0)
    proof = refine(site,methods,entry,bounds,sample,initial=best['predicates'] if best else None,
                   stats=stats,common=common)
    return dict(target=row['binary'],source=best['source'] if best else None,
                analyses=stats['analyses'],rounds=len(proof['trace']),status=proof['status'],
                retained=proof.get('retained'),failure=proof.get('kind'))


def experiment(report,records,pending):
    children = report['children']
    rows = children['candidates']
    def run(catalog,row):
        return attempt(catalog,row,report['methods'],'SingleCopy',children['recipe']['range'])
    return dict(cold=run([],pending),retrieved=run(records,pending),
                exactOnly=run([r for r in records if not r['guards']],pending),
                reverseCold=run([],rows['direct']),reverse=run(records,rows['direct']),
                early=run(records,rows['finalise']),late=run(records,rows['catchUp']))


if __name__ == '__main__':
    if len(sys.argv) == 4:
        result = build(Path(sys.argv[1]),sys.argv[2],sys.argv[3])
    else:
        report = json.loads((SOURCE/'parents-observed.json').read_text())
        if sys.argv[1:] == ['--learn']:
            result = learn(report)
        else:
            records = json.loads((SOURCE/'strategies.json').read_text())
            pending = json.loads((SOURCE/'pending-observed.json').read_text())
            result = experiment(report,records,pending)
    print(json.dumps(result,indent=2))
