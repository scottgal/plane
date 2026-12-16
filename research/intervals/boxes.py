"""Extract the pinned Overlaps predicate and compare controlled C# edits."""
import json
from pathlib import Path
import subprocess

from index import characterise, search

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent.parent / 'mostlylucid.packing/src/Mostlylucid.Packing/Spatial/BoxGeometry.cs'
DLL = ROOT / 'bin/Release/net10.0/Plane.dll'
# Reuse the input bounds and independent positive-volume definition, stopping
# before the old hand-translated predicate is checked.
domain, marker, _ = (ROOT / 'overlap.smt2').read_text().partition('(push)')
if not marker:
    raise ValueError('Missing end of geometry prelude')
DOMAIN = domain + """
(define-fun closed ((p Int) (w Int) (q Int) (v Int)) Bool
  (>= (ite (< (+ p w) (+ q v)) (+ p w) (+ q v)) (ite (> p q) p q)))
(define-fun meet () Bool
  (and (closed ax aw bx bw) (closed ay ad by bd) (closed az ah bz bh)))
"""
CASES = {'gap': '(not meet)', 'touch': '(and meet (not contract))', 'overlap': 'contract'}


def extract(expression=None):
    command = 'box' if expression is None else 'box-variant'
    output = subprocess.run(['dotnet', DLL, command, SOURCE], input=expression,
                            capture_output=True, text=True, check=True)
    return json.loads(output.stdout)


def variants(original):
    comparisons = original.split('&&')
    reversed_tests = []
    for comparison in comparisons:
        start, end = comparison.strip().split(' < ')
        reversed_tests.append(f'{end} <= {start}')
    return {
        'strict': original,
        'noSeparation': '!(' + ' || '.join(reversed_tests) + ')',
        'inclusive': original.replace(' < ', ' <= '),
        'oneSided': original.replace(' < ', ' <= ', 1),
        'narrowAddition': original.replace('(long)', '', 1)
    }


def build():
    source = extract()
    rows = {}
    models = {}
    for name, code in variants(source['original']).items():
        model = source['model'] if name == 'strict' else extract(code)['model']
        models[name] = model
        rows[name] = {case: characterise(model, predicate, DOMAIN) if model else 'unknown'
                      for case, predicate in CASES.items()}
    return dict(sourceHash=source['sourceHash'], models=models, rows=rows,
                allow=search(rows, False), reject=search(rows, True))


if __name__ == '__main__':
    print(json.dumps(build(), indent=2))
