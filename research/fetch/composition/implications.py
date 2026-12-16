"""Remove a direct proof from the recorded shared-reader experiment."""
import json

from contracts import CONTRACTS, SOURCE, implication
from parents import choose_shared


def experiment(report):
    recipe = report['children']['recipe']
    rows = report['children']['candidates']
    methods = report['methods']
    matrix = {a:{b:implication(recipe['range'],a,b) for b in CONTRACTS if b != a}
              for a in CONTRACTS}
    witness = matrix['firstComplete']['perCopy']
    replay, = [r for r in rows['completionOnly']['replays']
               if r['plan'] == witness['plan']]
    if (replay['actual'] != replay['expected'] or
            [step['counter'] for step in replay['steps']] != witness['counts']):
        raise ValueError('Reverse counterexample did not match the diagnostic replay')

    def omit(name,key):
        row = rows[name]
        reduced = dict(row,contracts={k:v for k,v in row['contracts'].items() if k != key})
        return choose_shared(methods,['History','SingleCopy'],recipe,{name:reduced},derive=True)

    return dict(bounds=recipe['range'],implications=matrix,reverseReplay=replay,
                missingDecision=omit('direct','firstComplete'),
                missingHistory=omit('completionOnly','perCopy'))


if __name__ == '__main__':
    print(json.dumps(experiment(json.loads((SOURCE/'parents-observed.json').read_text())),indent=2))
