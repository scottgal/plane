"""Contract implications over mathematical integers, independent of a reader build."""
import json
import subprocess

from contracts import CONTRACTS, solve


# Project a completed trace onto its first and last overlapping copies. For
# perCopy as a premise these are necessary conditions, so proving the result
# over this larger set covers every intermediate history. For a perCopy
# counterexample we construct exactly two copies, so no samples are omitted.
MODEL = """(set-logic QF_LIA)
(declare-const start Int)
(declare-const end Int)
(declare-const offset Int)
(declare-const firstEnd Int)
(declare-const firstCount Int)
(declare-const finalCount Int)
(assert (and (<= 0 start) (< start end) (<= 0 offset start) (< start firstEnd)))
(define-fun length () Int (- end start))
(define-fun complete () Bool (>= firstEnd end))
(define-fun overlap () Int (- (ite complete end firstEnd) start))
(assert (=> complete (= firstCount finalCount)))
(define-fun finalOutput () Bool (= finalCount length))
(define-fun firstComplete () Bool (and finalOutput (= (= firstCount length) complete)))
(define-fun perCopy () Bool (and finalOutput (= firstCount overlap)))
"""


def outcome(*conditions):
    script = MODEL + ''.join(f'(assert {c})\n' for c in conditions) + '(check-sat)\n'
    try:
        return solve(script)
    except (OSError,subprocess.SubprocessError):
        return 'unknown'


def implication(premise,target):
    if premise not in CONTRACTS or target not in CONTRACTS:
        return dict(status='unknown')
    # Reject vacuous implications. Both a complete first copy and a split
    # trace must be possible under the premise.
    for case in ('complete','(not complete)'):
        if outcome(premise,case) != 'sat':
            return dict(status='unknown')
    violation = f'(not {target})'
    result = outcome(premise,violation)
    if result == 'unsat':
        return dict(status='proved')
    if result != 'sat':
        return dict(status='unknown')

    # One byte followed by all remaining bytes. Prove this construction
    # witnesses failure for EVERY length >= 2, without enumerating lengths.
    first = 'length' if target == 'firstComplete' else '0'
    construction = ['(>= length 2)','(= firstEnd (+ start 1))',
                    f'(= firstCount {first})','(= finalCount length)']
    if (outcome(*construction) == 'sat' and
            outcome(*construction,f'(not (and {premise} {violation}))') == 'unsat'):
        return dict(status='counterexample',minLength=2,copies=['1','length - 1'],
                    counts=[first,'length'])
    return dict(status='unknown')


def experiment():
    matrix = {a:{b:implication(a,b) for b in CONTRACTS if a != b} for a in CONTRACTS}
    # If the count includes bytes preceding the slice, it can reach the
    # requested length before the first read reaches the end of the slice.
    raw = '(and finalOutput (= firstCount (- firstEnd offset)))'
    controls = dict(
        rawReadSize=outcome(raw,'(not firstComplete)'),
        missingFinalGuarantee=outcome('(= firstCount overlap)','(not firstComplete)'),
        singleByteMismatch=outcome('(= length 1)','finalOutput','(not perCopy)'))
    return dict(implications=matrix,controls=controls)


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))
