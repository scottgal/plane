"""Refine first-copy decisions only when an abstract mismatch needs explaining."""
import json
from itertools import combinations

from discover import DOMAIN, close
from induction import SOURCE, ask
from parents import infer
from vocabulary import Vocabulary, extract


def mismatch(kind,position,count):
    if kind == 'early':
        return f'(and (< {position} end) (= {count} (- end start)))'
    return f'(and (>= {position} end) (distinct {count} (- end start)))'


def refine(site,methods,entry,bounds,sample,*,initial=None,stats=None,common=None):
    trace = []
    unknown = dict(status='unknown',trace=trace)
    if bounds != [4092,4100] or infer(methods,entry)['required'] != 'firstComplete':
        return unknown
    try:
        update,terms = extract(site,methods,[entry])
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        return unknown
    # Start with the reader terms. Defer comparisons using the consumer's
    # payload length until a particular spurious mismatch needs splitting.
    omitted = [pair for pair in Vocabulary(terms).pairs if 'length' in pair]
    if initial is not None:
        # Look up names in the target vocabulary. Only the choice of
        # predicates transfers. No formula or previous conclusion is loaded.
        names = {' == '.join(p):p for p in Vocabulary(terms).pairs}
        if not initial or any(p not in names for p in initial):
            return unknown
        omitted = [pair for key,pair in names.items() if key not in initial]
    cache = {}

    def analyse(skip):
        key = frozenset(skip)
        if key not in cache:
            if stats is not None:
                stats['analyses'] = stats.get('analyses',0)+1
            vocab = Vocabulary(terms,omit=skip)
            proof = close(update,vocab.sample(sample,8),vocab.states,vocab.relation,common=common)
            if proof['status'] != 'inductive':
                return None
            relation = vocab.relation(proof['states'],'offset','copied')
            possible = []
            for kind in ('early','late'):
                conditions = (DOMAIN,'(> offset start)',relation,mismatch(kind,'offset','copied'))
                status = (ask(*conditions) if common is None else
                          common.check('relation.'+kind,None,*conditions))
                if status == 'sat':
                    possible.append(kind)
                elif status != 'unsat':
                    return None
            cache[key] = dict(predicates=[' == '.join(p) for p in vocab.pairs],
                              possible=possible,guarantees=proof['guarantees'])
        return cache[key]

    # Before the first overlapping read the counter is zero. Every prefix
    # here fits one read. Any partial overlap can be followed by the suffix.
    first = '(and (<= offset start) (= copied 0) (<= 1 size 4096) (> next start))'
    while True:
        current = analyse(omitted)
        if current is None:
            return unknown
        step = dict(current)
        trace.append(step)
        if 'firstComplete' in current['guarantees']:
            # The original reader comparison may now be redundant. Re-prove
            # every deletion, keeping at least one predicate in this grammar.
            retained = current
            for pair in Vocabulary(terms).pairs:
                if pair in omitted or len(retained['predicates']) == 1:
                    continue
                trial = analyse(omitted+[pair])
                if trial is not None and 'firstComplete' in trial['guarantees']:
                    retained = trial
                    omitted.append(pair)
            return dict(status='proved',trace=trace,retained=retained['predicates'])
        step['firstOverlap'] = {}
        for kind in current['possible']:
            answer = ask(DOMAIN,first,mismatch(kind,'next',f'(signed {update})'))
            if answer not in ('sat','unsat'):
                return unknown
            step['firstOverlap'][kind] = answer
            if answer == 'sat':
                return dict(status='counterexample',kind=kind,trace=trace)
        if not current['possible']:
            return unknown
        # Prefer the smallest addition that eliminates this particular
        # abstract failure. An exhausted vocabulary proves nothing.
        target = current['possible'][0]
        step['refine'] = target
        for width in range(1,len(omitted)+1):
            for add in combinations(omitted,width):
                remaining = [pair for pair in omitted if pair not in add]
                trial = analyse(remaining)
                if trial is None:
                    return unknown
                if target not in trial['possible']:
                    omitted = remaining
                    break
            else:
                continue
            break
        else:
            return unknown


def experiment(report):
    children = report['children']
    results = {}
    for name,row in children['candidates'].items():
        sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]
        result = refine(row['copySite'],report['methods'],'SingleCopy',children['recipe']['range'],sample)
        if result['status'] == 'unknown':
            raise ValueError(name)
        if result['status'] == 'counterexample':
            for replay in row['replays']:
                step = replay['steps'][0]
                actual = step['length'] == 8
                reported = step['counter'] == 8
                if actual != reported and ('early' if reported else 'late') == result['kind']:
                    result['replay'] = dict(plan=replay['plan'],covered=step['length'],count=step['counter'])
                    break
            else:
                raise ValueError('No diagnostic confirmation')
        results[name] = result
    return results


if __name__ == '__main__':
    print(json.dumps(experiment(json.loads((SOURCE/'parents-observed.json').read_text())),indent=2))
