"""Check explicit placement rules against the test and the surviving C# predicates."""
import argparse
from hashlib import sha256
import json
import subprocess

from boxes import extract_models
from discover import FIELDS, distinguish, fingerprint, identity, predict
from replay import replay
from test_recipe import HERE, matches

# Permit zero shared length on the listed axes when deciding a collision.
# All unlisted axes must have strictly positive shared length.
RULES = {'volume': '', 'contact': 'xyz', 'y-face': 'y'}


def contract(rule):
    terms = []
    for axis, size in zip('xyz','wdh'):
        a, b = 'a'+axis, 'b'+axis
        end_a, end_b = f'(+ {a} a{size})', f'(+ {b} b{size})'
        earlier = f'(ite (< {end_a} {end_b}) {end_a} {end_b})'
        later = f'(ite (> {a} {b}) {a} {b})'
        comparison = '>=' if axis in RULES[rule] else '>'
        terms.append(f'({comparison} {earlier} {later})')
    return '(and '+' '.join(terms)+')'


def expected(rule, case):
    # Independent executable oracle for test inputs and solver witnesses.
    a,b = case[:6],case[6:]
    for i,axis in enumerate('xyz'):
        shared = min(a[i]+a[i+3], b[i]+b[i+3])-max(a[i], b[i])
        if shared < 0 or (shared == 0 and axis not in RULES[rule]):
            return False
    return True


def outcome(recipe, checks, rule):
    bits = ''.join('1' if expected(rule,identity(q)) else '0' for q in recipe['inputs'])
    winners = [n for n,row in checks.items() if row['status']=='proved']
    if bits not in recipe['accepted']:
        status, winners = 'conflictingRequirements', []
    elif winners:
        status = 'matched'
    elif not checks or any(row['status'] != 'refuted' for row in checks.values()):
        status = 'unresolved'
    else:
        status = 'noMatch'
    return dict(status=status, matches=winners, requiredBits=bits)


def check(model, rule):
    try:
        status, case = distinguish(model,contract(rule))
    except subprocess.TimeoutExpired:
        return dict(status='unknown')
    if status == 'unsat':
        return dict(status='proved')
    if status != 'sat':
        return dict(status='unknown')
    return dict(status='refuted', inputs=dict(zip(FIELDS,case)), expected=expected(rule,case))


def build(evidence):
    digest, models = extract_models(extended=True)
    index, recipe = evidence['index'], evidence['recipe']
    if digest != index['sourceHash']:
        raise ValueError('Source changed')
    names = matches(recipe,index,distinct_origins=True)
    for n in names:
        if not models.get(n) or fingerprint(models[n]) != index['fingerprints'].get(n):
            raise ValueError(f'Stale model for {n}')
    results, pending = {}, []
    for rule in RULES:
        cases = [identity(q) for q in recipe['inputs']]
        for case in cases:
            if predict({'rule':contract(rule)},case)['rule'] != expected(rule,case):
                raise ValueError('Contract disagrees with executable oracle')
        checks = {name:check(models[name],rule) for name in names}
        results[rule] = dict(contractHash=fingerprint(contract(rule)), checks=checks)
        for name, row in checks.items():
            if row['status']=='refuted':
                pending.append((name,row))
    if pending:
        cases = list(dict.fromkeys(identity(row['inputs']) for _,row in pending))
        actual = dict(zip(cases,replay(cases,extended=True)))
        for name,row in pending:
            value = actual[identity(row['inputs'])][name]
            if value == row['expected']:
                raise ValueError(f'Compiled replay contradicted witness for {name}')
            row['compiled'] = value
    return dict(recipeHash=stamp(evidence),rules=results)


def stamp(evidence):
    return sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest()


def lookup(evidence, report, rule):
    if report['recipeHash'] != stamp(evidence):
        raise ValueError('Changed test evidence')
    entry = report['rules'][rule]
    if entry['contractHash'] != fingerprint(contract(rule)):
        raise ValueError('Changed contract')
    checks = entry['checks']
    if set(checks) != set(matches(evidence['recipe'],evidence['index'],distinct_origins=True)):
        raise ValueError('Incomplete report')
    return outcome(evidence['recipe'],checks,rule)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['build',*RULES])
    parser.add_argument('--explain',action='store_true',help='include proof outcomes and compiled counterexamples')
    args = parser.parse_args()
    evidence = json.loads((HERE/'recipe.json').read_text())
    if args.mode == 'build':
        print(json.dumps(build(evidence),indent=2))
    else:
        report = json.loads((HERE/'acceptance.json').read_text())
        result = lookup(evidence,report,args.mode)
        if args.explain:
            result['acceptedBits'] = evidence['recipe']['accepted']
            result['checks'] = report['rules'][args.mode]['checks']
        print(json.dumps(result,indent=2))
