"""Induction over the extracted counter transition, conditional on the overlap helpers."""
from contextlib import contextmanager
import json
import subprocess

from contracts import SOURCE, solve, transition

INT_MAX = 2**31-1
MODEL = """(set-logic QF_LIA)
(declare-const start Int)
(declare-const end Int)
(declare-const offset Int)
(declare-const size Int)
(declare-const copied Int)
(assert (<= 0 start))
(assert (< start end))
(define-fun representable () Bool (<= end 2147483647))
(define-fun covered ((p Int)) Int
  (ite (<= p start) 0 (- (ite (< p end) p end) start)))
(define-fun signed ((x Int)) Int (- (mod (+ x 2147483648) 4294967296) 2147483648))
(define-fun next () Int (+ offset size))
(define-fun first () Int (ite (< offset start) start offset))
(define-fun last () Int (ite (> next end) end next))
(define-fun invariant () Bool
  (and (<= 0 offset 2147483647) (= copied (covered offset))))
(define-fun allowed () Bool
  (and invariant (<= 1 size 4096) (<= size (- 2147483647 offset))))
"""

# Only addition and subtraction occur inside an extracted expression, with
# guards on original locals. Reducing once gives the same low 32 bits.
def obligations(update):
    after = f'(ite (< first last) (signed {update}) copied)'
    return {
        'base': ('(and (= offset 0) (= copied 0))','invariant'),
        'step': ('allowed',f'(and (<= 0 next 2147483647) (= {after} (covered next)))'),
        'exit': ('(and invariant (>= offset end))','(= copied (- end start))'),
    }


def query_text(*conditions):
    return MODEL + ''.join(f'(assert {c})\n' for c in conditions) + '(check-sat)\n'


def ask(*conditions):
    try:
        return solve(query_text(*conditions))
    except (OSError,subprocess.SubprocessError):
        return 'unknown'


def domain_for(bounds):
    if bounds is None:
        return 'representable'
    if (not isinstance(bounds,list) or len(bounds) != 2
            or any(type(n) != int for n in bounds) or not 0 <= bounds[0] < bounds[1] <= INT_MAX):
        raise ValueError('Invalid counter interval')
    return f'(and representable (= start {bounds[0]}) (= end {bounds[1]}))'


class CommonObligations:
    """Answers shared only during one comparison of candidate readers."""

    def __init__(self):
        self._answers = {}
        self._writes = self._answers
        self.hits = []

    @contextmanager
    def reader(self):
        # Delay publication so repeated queries inside one refinement do
        # not inflate the measured savings between readers.
        pending = {}
        if self._writes is not self._answers:
            raise ValueError('Nested reader')
        self._writes = pending
        try:
            yield self
            self._answers.update(pending)
        finally:
            self._writes = self._answers

    def check(self,label,expected,*conditions):
        key = (label,expected,query_text(*conditions))
        if key in self._answers:
            self.hits.append(label)
            return self._answers[key]
        result = ask(*conditions)
        # For classification queries either definite answer is informative.
        if result in ('sat','unsat') and expected in (None,result):
            self._writes[key] = result
        return result


def prove_counter(site,bounds=None,*,query=ask,common=None):
    try:
        update = transition(site)
        domain = domain_for(bounds)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        return dict(status='unknown')
    checks = {}
    for name,(given,goal) in obligations(update).items():
        premise = (query(domain,given) if common is None else
                   common.check(name+'.premise','sat',domain,given))
        if premise != 'sat':
            return dict(status='unknown')
        conditions = (domain,given,f'(not {goal})')
        # Only the preservation goal contains the compiled update. Its
        # prediction remains local even if two implementations look alike.
        if common is None or name == 'step':
            result = query(*conditions)
        else:
            result = common.check(name+'.goal','unsat',*conditions)
        if result not in ('sat','unsat'):
            return dict(status='unknown')
        checks[name] = 'proved' if result == 'unsat' else 'failed'
    status = 'proved' if all(v == 'proved' for v in checks.values()) else 'failed'
    return dict(status=status,update=update,checks=checks)


def experiment(report):
    bounds = report['recipe']['range']
    results = {}
    for name,row in report['candidates'].items():
        site = row['copySite']
        proof = prove_counter(site,bounds)
        if proof['status'] == 'failed':
            # Establish reachability separately. A failed induction step alone
            # need not be a concrete execution from the initial state.
            witness = next(r for r in row['replays'] if r['steps'][0]['counter'] != r['steps'][0]['length'])
            step = witness['steps'][0]
            proof['firstMismatch'] = dict(plan=witness['plan'],expected=step['length'],
                                          observed=step['counter'])
        results[name] = proof
    direct = report['candidates']['direct']['copySite']
    update = transition(direct)
    # Relax the endpoint and offset guards only for the synthetic overflow
    # control. The real reader rejects this step well before the boundary.
    crossing = ['invariant','(= start 0)','(= end 2147483648)',
                '(= offset 2147483647)','(= size 1)']
    return dict(bounds=bounds,readers=results,generalDirect=prove_counter(direct),
                boundary=dict(lastLegal=ask('allowed','(= next 2147483647)','(= start 0)',
                                            '(= end next)','(= size 1)',f'(= (signed {update}) end)'),
                              beyondLimit=ask(*crossing,'allowed'),
                              uncheckedWrap=ask(*crossing,f'(= (signed {update}) (- 2147483648))')))


if __name__ == '__main__':
    print(json.dumps(experiment(json.loads((SOURCE/'contracts-observed.json').read_text())),indent=2))
