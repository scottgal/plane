"""Use an exact routing query once more in the same reader's induction proof."""
from contextlib import nullcontext
import json
from unittest.mock import patch

import induction
from contracts import transition
from induction import SOURCE, ask, domain_for, obligations, prove_counter, query_text
from parents import infer
from strategies import attempt


class StepQuery:
    """A single run's successful SMT query. No imported verdicts or cross-run cache."""

    def __init__(self):
        self.proved = None
        self.hits = 0

    def predict(self,site,bounds):
        self.proved = None
        given,goal = obligations(transition(site))['step']
        conditions = (domain_for(bounds),given,f'(not {goal})')
        result = ask(*conditions)
        if result == 'unsat':
            self.proved = query_text(*conditions)
        return result

    def verify(self,*conditions):
        if self.proved == query_text(*conditions):
            self.proved = None
            self.hits += 1
            return 'unsat'
        return ask(*conditions)


def verify(row,methods,entry,bounds,records,*,reuse,common=None):
    if bounds != [4092,4100] or infer(methods,entry)['required'] != 'firstComplete':
        return dict(status='unknown')
    route = StepQuery()
    try:
        prediction = route.predict(row['copySite'],bounds)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        return dict(status='unknown')
    if prediction != 'unsat':
        # A failed step can be unreachable. Only refinement can reject the
        # reader here. With no hint fall back to the default search.
        catalog = [r for r in records if 'count == length' in r['predicates']] if prediction == 'sat' else []
        with common.reader() if common is not None else nullcontext():
            result = attempt(catalog,row,methods,entry,bounds,common=common)
        return dict(path='refine',status=result['status'],failure=result.get('failure'),hits=0)

    proof = prove_counter(row['copySite'],bounds,query=route.verify if reuse else ask,common=common)
    if proof['status'] != 'proved':
        return dict(status='unknown')
    # Exact progress entails this comparison at every overlap, including
    # the first. The exit obligation separately establishes the final count.
    conditions = (domain_for(bounds),'invariant','(> offset start)',
                  '(xor (= copied (- end start)) (>= offset end))')
    consumer = (ask(*conditions) if common is None else
                common.check('firstComplete.goal','unsat',*conditions))
    return dict(path='induction',status='proved' if consumer == 'unsat' else 'unknown',
                checks=proof['checks'],consumer=consumer,hits=route.hits)


def experiment(rows,methods,records):
    results = {}
    for name,row in rows.items():
        trials = {}
        for mode in ('repeat','reuse'):
            with patch('induction.solve',wraps=induction.solve) as solver:
                result = verify(row,methods,'SingleCopy',[4092,4100],records,reuse=mode=='reuse')
                if result['status'] != row['contracts']['firstComplete']['status']:
                    raise ValueError('Disagreement with bounded check')
                trials[mode] = dict(**result,totalQueries=solver.call_count)
        results[name] = trials
    return results


if __name__ == '__main__':
    rows = json.loads((SOURCE/'predict-readers.json').read_text())
    records = json.loads((SOURCE/'strategies.json').read_text())
    methods = json.loads((SOURCE/'parents-observed.json').read_text())['methods']
    print(json.dumps(experiment(rows,methods,records),indent=2))
