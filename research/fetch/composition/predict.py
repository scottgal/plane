"""Test whether the previous count helps route proof searches."""
import json
from pathlib import Path
import sys

from unittest.mock import patch

import induction
from contracts import transition
from copy_site import BASELINE, normalise
from induction import ask, obligations
from strategies import SOURCE, attempt, build
from streaming import TRANSFER_VARIANTS


def coefficient(term):
    """Coefficient of the old counter on one add/sub path, modulo 2^32."""
    if isinstance(term,tuple):
        op,left,right = term
        if op not in ('add','sub'):
            raise ValueError('Non-affine counter')
        return (coefficient(left) + (1 if op == 'add' else -1)*coefficient(right)) % 2**32
    return int(term == 'copied')


def route(mode,records,site):
    if mode == 'cold':
        return []
    if mode == 'guard':
        return records
    update = transition(site)
    if mode == 'dependency':
        _,paths = normalise(site.get('listing',BASELINE.read_text()))
        exact = any(coefficient(path[2]) for path in paths.values())
    elif mode == 'step':
        given,goal = obligations(update)['step']
        result = ask('(and (= start 4092) (= end 4100))',given,f'(not {goal})')
        if result not in ('sat','unsat'):
            return []
        exact = result == 'unsat'
    else:
        raise ValueError(mode)
    # A hint changes the starting vocabulary only. The target still has
    # to pass the full refinement checks, including the base case.
    if exact:
        return []
    return [r for r in records if 'count == length' in r['predicates']]


def measure(mode,records,row,methods):
    # Count solver launches in the single-threaded spike, including routing.
    with patch('induction.solve',wraps=induction.solve) as solver:
        catalog = route(mode,records,row['copySite'])
        routing = solver.call_count
        result = attempt(catalog,row,methods,'SingleCopy',[4092,4100])
        return dict(status=result['status'],analyses=result['analyses'],
                    routingQueries=routing,totalQueries=solver.call_count)


def experiment(rows,records,methods):
    results = {}
    for name,row in rows.items():
        trials = {mode:measure(mode,records,row,methods)
                  for mode in ('cold','guard','dependency','step')}
        if any(t['status'] != row['contracts']['firstComplete']['status'] for t in trials.values()):
            raise ValueError('Disagreement with bounded check')
        results[name] = trials
    return results


if __name__ == '__main__':
    if len(sys.argv) == 4:
        rows = {name:build(Path(sys.argv[1]),sys.argv[2],sys.argv[3],name)
                for name in sorted(TRANSFER_VARIANTS)}
        print(json.dumps(rows,indent=2))
    else:
        rows = json.loads((SOURCE/'predict-readers.json').read_text())
        records = json.loads((SOURCE/'strategies.json').read_text())
        methods = json.loads((SOURCE/'parents-observed.json').read_text())['methods']
        print(json.dumps(experiment(rows,records,methods),indent=2))
