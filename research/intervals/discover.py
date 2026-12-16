"""Discover distinguishing examples using only input bounds and candidate predicates."""
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess
import argparse

from boxes import extract_models
from replay import replay

FIELDS = [box + field for box in 'ab' for field in 'xyzwdh']
BOUNDS = '(set-logic QF_LIA)\n' + ''.join(
    f'(declare-const {key} Int)\n(assert (and (<= {low} {key}) (<= {key} 2147483647)))\n'
    for key in FIELDS for low in ['(- 2147483648)' if key[1] in 'xyz' else '1'])


def solve(query):
    return subprocess.run(['z3', '-in'], input=BOUNDS+query, text=True,
                          capture_output=True, check=True, timeout=15).stdout.strip()


def distinguish(left, right):
    query = f'(assert (distinct {left} {right}))\n'
    status = solve(query+'(check-sat)')
    if status != 'sat':
        return status, None
    # Prefer short examples without restricting what counts as a witness.
    norms = ' '.join(f'(ite (< {k} 0) (- {k}) {k})' for k in FIELDS)
    minimise = f'(minimize (+ {norms}))\n' + ''.join(f'(minimize {k})\n' for k in FIELDS)
    output = solve(query + minimise + '(check-sat)\n(get-value ('+' '.join(FIELDS)+'))')
    values = re.findall(r'\(([ab][xyzwdh]) (?:\(- (\d+)\)|(\d+))\)', output)
    if [key for key, _, _ in values] != FIELDS:
        raise ValueError(output)
    return status, tuple(-int(n) if n else int(p) for _, n, p in values)


def predict(models, case):
    fixed = ''.join(f'(assert (= {k} {v if v >= 0 else f"(- {-v})"}))\n'
                    for k, v in zip(FIELDS, case))
    queries = ''.join(f'(push)\n(assert {m})\n(check-sat)\n(pop)\n' for m in models.values())
    results = solve(fixed+'(check-sat)\n'+queries).splitlines()
    if results[0] != 'sat' or len(results) != len(models)+1 or set(results)-{'sat','unsat'}:
        raise ValueError(results)
    return dict(zip(models, (answer == 'sat' for answer in results[1:])))


def discover(extended=False):
    digest, extracted = extract_models(extended)
    models = {name: model for name, model in extracted.items() if model}
    questions, equal, unresolved = [], [], []
    for a, b in combinations(models, 2):
        if any(q['answers'][a] != q['answers'][b] for q in questions):
            continue
        status, case = distinguish(models[a], models[b])
        if status != 'sat':
            (equal if status == 'unsat' else unresolved).append([a,b])
            continue
        answers = predict(models, case)
        if answers[a] == answers[b]:
            raise ValueError('Witness failed to distinguish the requested pair')
        questions.append(dict(pair=[a,b], inputs=dict(zip(FIELDS,case)), answers=answers))
    outputs = replay([list(q['inputs'].values()) for q in questions], extended)
    for q, actual in zip(questions, outputs):
        if any(actual[name] != answer for name, answer in q['answers'].items()):
            raise ValueError(f"Compiled disagreement for {q}: {actual}")
    return dict(sourceHash=digest, unsupported=sorted(set(extracted)-set(models)),
                equivalent=equal, unresolved=unresolved, questions=questions)


def search(report, answers):
    if len(answers) != len(report['questions']) or set(answers)-set('01?'):
        raise ValueError('Supply one 1, 0 or ? per question')
    if not report['questions']:
        raise ValueError('No observations')
    return [name for name in report['questions'][0]['answers']
            if all(bit == '?' or q['answers'][name] == (bit == '1')
                   for q, bit in zip(report['questions'], answers))]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extend', action='store_true', help='include the Y-axis edit')
    parser.add_argument('answers', nargs='?', help='search saved results using 0, 1 or ?')
    args = parser.parse_args()
    if args.answers is None:
        print(json.dumps(discover(args.extend), indent=2))
    else:
        path = Path(__file__).with_name('extended.json' if args.extend else 'questions.json')
        try:
            print(*search(json.loads(path.read_text()), args.answers))
        except ValueError as exc:
            parser.error(str(exc))
