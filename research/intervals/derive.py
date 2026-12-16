"""Counterexample-guided search over a small family of appointment adapters."""
import argparse
from itertools import permutations
import json
from pathlib import Path
import re
import subprocess

from acceptance import contract
from discover import solve
from salon import (BASE, HERE, MAX, assess, bindings, emit_checked, expected, obligation,
                   recipe)


def propose(rule, maximum, cases, layouts):
    # Choose a permutation and an integer spacing. Minimise spacing first.
    query = f"""(declare-const choice Int)
(declare-const spacing Int)
(assert (and (<= 1 spacing) (<= spacing {MAX})))
(assert (<= (* spacing {maximum}) {MAX}))
(assert (and (<= 0 choice) (< choice {len(layouts)})))
"""
    for case in cases:
        answer = expected(case,maximum)
        if answer not in ('free','clash'):
            raise ValueError('Invalid training case')
        for i,layout in enumerate(layouts):
            term = f"(let {bindings(layout,'spacing',case)} {contract(rule)})"
            if answer == 'free':
                term = f'(not {term})'
            query += f'(assert (=> (= choice {i}) {term}))\n'
    query += '(minimize spacing)\n(minimize choice)\n(check-sat)\n'
    status = solve(query)
    if status != 'sat':
        return status, None
    result = solve(query+'(get-value (choice spacing))')
    values = re.search(r'\(choice (\d+)\)\s+\(spacing (\d+)\)',result)
    if not values:
        raise ValueError(result)
    i,stride = map(int,values.groups())
    return 'sat',dict(recipe(stride,maximum),layout=list(layouts[i]))


def derive(rule, maximum, layouts=tuple(permutations(BASE)), budget=16):
    recipe(1,maximum)
    cases, history = [], []
    for _ in range(budget):
        try:
            status, request = propose(rule,maximum,cases,layouts)
            if status != 'sat':
                return dict(status='noMatch' if status=='unsat' else 'unresolved', history=history)
            proof = obligation(rule,request)
        except subprocess.TimeoutExpired:
            break
        history.append(dict(layout=request['layout'],stride=request['stride'],**proof))
        if proof['status']=='proved':
            return dict(status='proved',request=request,history=history)
        if proof['status']!='refuted' or proof['case'] in cases:
            break
        cases.append(proof['case'])
    return dict(status='unresolved',history=history)


def search(maximum, directory, emit=None):
    attempts = []
    for path in sorted(directory.glob('*.json')):
        record = json.loads(path.read_text())
        result = derive(record['entry']['rule'],maximum)
        attempts.append(result)
        if result['status'] != 'proved':
            continue
        request = result['request']
        checked = assess(record,request)
        if checked['status'] != 'reused':
            result['status'] = 'unresolved'
            continue
        if emit is not None:
            emit_checked(record,checked,emit)
        return dict(status='reused',attempts=attempts,checked=checked)
    status = 'noMatch' if attempts and all(r['status']=='noMatch' for r in attempts) else 'unresolved'
    return dict(status=status,attempts=attempts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--maximum',type=int,default=MAX)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    print(json.dumps(search(args.maximum,HERE/'generated',args.emit),indent=2))
