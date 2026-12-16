"""Characterise four hand-written models on one axis. Run with Python 3 and z3."""
import json
import subprocess
import sys

DOMAIN = """(set-logic QF_LIA)
(declare-const a Int)
(declare-const b Int)
(declare-const c Int)
(declare-const d Int)
(assert (and (< a b) (< c d)))
(define-fun left () Int (ite (> a c) a c))
(define-fun right () Int (ite (< b d) b d))
"""
CASES = {'gap': '(< right left)', 'touch': '(= right left)', 'overlap': '(> right left)'}
MODELS = {
    'strict': '(and (< a d) (< c b))',
    'noSeparation': '(not (or (<= b c) (<= d a)))',
    'inclusive': '(and (<= a d) (<= c b))',
    'oneSided': '(and (<= a d) (< c b))',
}


def solve(condition, domain=DOMAIN):
    query = domain + f'(assert {condition})\n(check-sat)\n'
    return subprocess.run(['z3', '-in'], input=query, text=True,
                          capture_output=True, check=True).stdout.strip()


def characterise(model, case, domain=DOMAIN):
    yes = solve(f'(and {case} {model})', domain)
    no = solve(f'(and {case} (not {model}))', domain)
    if yes == no == 'unsat':
        raise ValueError('Empty case')
    return {('sat', 'unsat'): True, ('unsat', 'sat'): False,
            ('sat', 'sat'): 'both'}.get((yes, no), 'unknown')


def build():
    return {name: {key: characterise(model, case) for key, case in CASES.items()}
            for name, model in MODELS.items()}


def search(rows, contact):
    required = {'gap': False, 'touch': contact, 'overlap': True}
    return [name for name, row in rows.items() if row == required]


if __name__ == '__main__':
    if sys.argv[1:] == ['build']:
        print(json.dumps(build(), indent=2))
    elif sys.argv[1:] in (['allow'], ['reject']):
        print(*search(json.load(sys.stdin), sys.argv[1] == 'reject'))
    else:
        sys.exit('build > rows.json | allow < rows.json | reject < rows.json')
