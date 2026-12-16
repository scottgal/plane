"""Compare isolated and composition-scoped checks on the same reader candidates."""
import json
from unittest.mock import patch

import induction
from induction import CommonObligations, SOURCE
from reuse import verify


def compare(rows,methods,records,*,share):
    common = CommonObligations() if share else None
    readers = {}
    with patch('induction.solve',wraps=induction.solve) as solver:
        for name,row in rows.items():
            before = solver.call_count
            start = len(common.hits) if share else 0
            result = verify(row,methods,'SingleCopy',[4092,4100],records,reuse=True,common=common)
            readers[name] = dict(result=result,queries=solver.call_count-before,
                                 shared=common.hits[start:] if share else [])
        return dict(totalQueries=solver.call_count,readers=readers)


def experiment(rows,methods,records):
    local = compare(rows,methods,records,share=False)
    shared = compare(rows,methods,records,share=True)
    for name,row in rows.items():
        result = shared['readers'][name]['result']
        if (result != local['readers'][name]['result']
                or result['status'] != row['contracts']['firstComplete']['status']):
            raise ValueError(f'Disagreement for {name}')
    return dict(local=local,shared=shared)


if __name__ == '__main__':
    rows = json.loads((SOURCE/'predict-readers.json').read_text())
    records = json.loads((SOURCE/'strategies.json').read_text())
    methods = json.loads((SOURCE/'parents-observed.json').read_text())['methods']
    print(json.dumps(experiment(rows,methods,records),indent=2))
