"""Learn outward endpoint shifts from same-room examples, then emit a rank caller."""
import re
import subprocess


def model(names, constraints, objectives):
    declarations = ' '.join(f'(declare-const {x} Int)' for x in names)
    query = f'(set-logic QF_LIA) {declarations} {constraints} {objectives} (check-sat)'
    def run(text):
        return subprocess.run(['z3','-in'],input=text,text=True,capture_output=True,
                              check=True,timeout=15).stdout.strip()
    status = run(query)
    if status == 'unsat':
        return None
    if status != 'sat':
        raise ValueError(status)
    answer = run(query + ' (get-value (' + ' '.join(names) + '))')
    values = re.findall(r'\(([a-z]) (\d+)\)',answer)
    if not answer.startswith('sat\n') or ''.join(k for k,_ in values) != names:
        raise ValueError(answer)
    return tuple(int(value) for _,value in values)


def overlaps(pair, shifts):
    s,e,t,u = pair
    p,q,r,v = shifts
    return f'(and (< (- {s} {p}) (+ {u} {v})) (< (- {t} {r}) (+ {e} {q})))'


def fit(examples):
    # No access to the gap. Prefer the least total movement, then unchanged starts.
    rules = ''.join(f'(assert (<= 0 {x} 2016))' for x in 'pqrv')
    for pair, clash in examples:
        rules += f'(assert (= {overlaps(pair,"pqrv")} {str(clash).lower()}))'
    return model('pqrv',rules,'(minimize (+ p q r v)) (minimize (+ p r))')


def counterexample(shifts, gap, window=2016, *, earliest=False):
    # Ask first for the widest separation the current proposal gets wrong.
    rules = f"""
    (assert (and (<= 0 s) (< s e) (<= e {window}) (<= 0 t) (< t u) (<= u {window})))
    (define-fun distance () Int (ite (> (- t e) (- s u)) (- t e) (- s u)))
    (assert (distinct {overlaps("setu",shifts)} (< distance {gap})))
    """
    objective = '(minimize (ite (> e u) e u))' if earliest else '(maximize distance)'
    return model('setu',rules,objective+' (minimize (+ s e t u)) (minimize s)')


MAX_WINDOW = 365 * 288


def validate_window(window):
    if type(window) is not int or not 2016 <= window <= MAX_WINDOW:
        raise ValueError('Use a window of one week to 365 days in five-minute slots')


def derive(gap, window=2016):
    validate_window(window)
    if type(gap) is not int or not 0 <= gap <= 2016:
        raise ValueError('Expected 0 to 2016 five-minute slots')
    examples, trace = [], []
    while True:
        candidate = fit(examples)
        if candidate is None:
            raise ValueError('No outward shifts fit the examples')
        pair = counterexample(candidate,gap,window)
        if pair is None:
            return dict(outwardSlots=list(candidate), rejected=trace)
        s,e,t,u = pair
        clash = max(t-e,s-u) < gap
        if (pair,clash) in examples:
            raise ValueError('Repeated counterexample')
        examples.append((pair,clash))
        trace.append(dict(outwardSlots=list(candidate), endpoints=list(pair), clash=clash))


def render(shifts):
    args = [f'{name} {op} {n}' if n else name
            for name,op,n in zip('setu','-+-+',shifts)]
    s,e,t,u = args
    return f"""internal static class Turnaround
{{
    public static bool Clash(int a, int s, int e, int b, int t, int u) =>
        Rank.Clash(a, {s}, {e}, b, {t}, {u});
}}
"""
