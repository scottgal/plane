"""Compare release, first-copy completion and running-count obligations on the same managed readers."""
import json
from pathlib import Path
import re
import subprocess
import sys

from copy_site import BASELINE, evidence, inspect_copy, normalise, predict_progress
from streaming import (SOURCE, OBLIGATIONS, EXPECTED, FIXTURE_LENGTH, compile_reader,
                       interval, probe, prove, replay_plan)


def expression(term):
    if type(term) is int:
        return str(term)
    if term in ('first','last','size','offset','copied'):
        return term
    if isinstance(term,tuple) and term[0] in ('add','sub'):
        op = '+' if term[0] == 'add' else '-'
        return f'({op} {expression(term[1])} {expression(term[2])})'
    raise ValueError('Unsupported counter expression')


def transition(site):
    text = site.get('listing',BASELINE.read_text())
    if site != evidence(text) or not (site['flowMatches'] or site.get('paths')):
        raise ValueError('Missing caller evidence')
    _, paths = normalise(text)
    _, baseline = normalise(BASELINE.read_text())
    # This experiment relaxes accounting only. Require exactly the reviewed copy.
    if any(path[:2] != baseline['direct'][:2] for path in paths.values()):
        raise ValueError('Unreviewed copy')
    if 'direct' in paths:
        return expression(paths['direct'][2])
    guard, = [key for key in paths if '==' in key]
    variable, _, value = guard.split()
    yes = expression(paths[guard][2])
    no = expression(paths[guard.replace('==','!=')][2])
    return f'(ite (= {variable} {value}) {yes} {no})'


def query(update, bounds, contract, count):
    # Only overlapping reads can update copied. The initial prefix can end anywhere
    # up to start. Consecutive overlapping reads must abut, with no skipped bytes.
    start, end = bounds
    lines = ['(set-logic QF_LIA)',
             '(define-fun step ((offset Int) (size Int) (first Int) (last Int) (copied Int)) Int '
             f'(mod {update} 4294967296))',
             '(declare-const prefix Int)', f'(assert (and (<= 0 prefix) (<= prefix {start})))',
             '(define-fun p0 () Int prefix)', '(define-fun c0 () Int 0)']
    errors = []
    for i in range(count):
        j = i+1
        first = start if i == 0 else f'p{i}'
        last = end if j == count else f'p{j}'
        lines.extend([f'(declare-const n{i} Int)',f'(assert (and (<= 1 n{i}) (<= n{i} 4096)))',
                      f'(define-fun p{j} () Int (+ p{i} n{i}))',
                      f'(assert (and (> p{j} {start}) (<= p{j} 10485760)))',
                      f'(assert ({"<" if j < count else ">="} p{j} {end}))',
                      f'(define-fun c{j} () Int (step p{i} n{i} {first} {last} c{i}))'])
        if contract == 'firstComplete' and j == 1:
            # The parent only tests equality. Compare that Boolean in both
            # directions, while retaining the final release obligation below.
            errors.append(f'(xor (= c1 {end-start}) (>= p1 {end}))')
        if contract == 'perCopy' or j == count:
            errors.append(f'(distinct c{j} (- {last} {start}))')
    lines.extend(['(assert (or '+' '.join(errors)+'))','(minimize prefix)','(check-sat)'])
    return '\n'.join(lines)+'\n'


def check(site, bounds, contract):
    if bounds != [4092,4100] or contract not in ('finalOutput','firstComplete','perCopy'):
        return {'status':'unknown'}
    def solve(script):
        return subprocess.check_output(['z3','-in'],input=script,text=True,timeout=5).strip()
    try:
        update = transition(site)
        for count in range(1,9):
            script = query(update,bounds,contract,count)
            status = solve(script)
            if status == 'unsat':
                continue
            if status != 'sat':
                return {'status':'unknown'}
            keys = ['prefix']+[f'n{i}' for i in range(count)]
            response = solve(script+'(get-value ('+' '.join(keys)+'))')
            values = dict(re.findall(r'\((prefix|n\d+) (\d+)\)',response))
            prefix, *sizes = [int(values[key]) for key in keys]
            plan = ([prefix] if prefix else []) + sizes
            return dict(status='counterexample',plan=plan)
        return dict(status='proved',maxCopies=8)
    except (ValueError,KeyError,TypeError,OSError,subprocess.SubprocessError):
        return {'status':'unknown'}


def select_contract(recipe, rows, contract):
    if contract not in recipe['contracts']:
        return None
    for name in recipe['preference']:
        row = rows.get(name,{})
        samples = row.get('allocatedBytes',[])
        if (row.get('interval') != interval(recipe) or row.get('outcomes') != EXPECTED
                or row.get('proofs') != dict.fromkeys(OBLIGATIONS,'proved')
                or len(samples) != 5 or any(type(x) != int or not 0 < x <= recipe['maxAllocatedBytes']
                                           for x in samples)):
            continue
        result = row.get('contracts',{}).get(contract)
        if (result == dict(status='proved',maxCopies=8)
                and result == check(row.get('copySite',{}),interval(recipe),contract)):
            return name
    return None


def run(root,sdk,core):
    recipe = json.loads((SOURCE/'contracts.json').read_text())
    rows = {}
    for name in recipe['preference']:
        work = root/name
        variant = None if name == 'direct' else name
        cmd, binary = compile_reader(work,sdk,'Streamed',recipe,mutation=variant)
        site = inspect_copy(root,cmd[-1])
        row = dict(binary=binary,copySite=site,proofs=prove(root,cmd[-1],core),
                   **probe(work,cmd,bytes(range(256))*40960,recipe))
        row['contracts'] = {key:check(site,interval(recipe),key) for key in recipe['contracts']}
        rows[name] = row
    selected = {key:select_contract(recipe,rows,key) for key in recipe['contracts']}
    if selected != {'finalOutput':'finalise','firstComplete':'completionOnly','perCopy':'direct'}:
        raise ValueError(selected)
    # Replay every distinct counterexample against all candidates after selection.
    plans = sorted({tuple(result['plan']) for row in rows.values()
                    for result in row['contracts'].values() if result['status']=='counterexample'})
    if len(plans) < 2:
        raise ValueError('Expected multiple schedules')
    for name,row in rows.items():
        work = root/name
        cmd = [sdk,work/'out/reader.dll']
        twin, row['probeBinary'] = compile_reader(root/(name+'Probe'),sdk,'Streamed',recipe,
                                                 mutation=None if name == 'direct' else name,observe=True)
        row['replays'] = []
        for i,plan in enumerate(plans):
            prediction = predict_progress(row['copySite'],interval(recipe),plan,FIXTURE_LENGTH)
            actual = replay_plan(work,cmd,recipe,plan,i)
            diagnostic = replay_plan(work,twin,recipe,plan,f'probe-{i}',observe=True)
            steps = diagnostic.pop('steps')
            if (actual != diagnostic or prediction['release'] != (actual['actual'] is not None)
                    or actual['actual'] not in (None,actual['expected'])
                    or [(s['length'],s['counter']) for s in steps] !=
                       [(s['length'],s['counter']) for s in prediction['steps']]):
                raise ValueError((name,plan))
            row['replays'].append(dict(**actual,steps=steps))
    return dict(recipe=recipe,candidates=rows,selected=selected)


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]),indent=2))
