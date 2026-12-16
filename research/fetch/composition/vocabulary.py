"""Generate equality predicates from the reviewed copy block and observable branches."""
from itertools import combinations, product
import json

from copy_site import BASELINE, normalise
from discover import SOURCE, close, transition
from parents import comparison, infer


def extract(site,methods,entries):
    # transition validates the recorded listing, local layout, counter store
    # and every span before we assign meaning to the operands.
    update = transition(site)
    _,paths = normalise(site.get('listing',BASELINE.read_text()))
    terms = {}
    for source,_,_ in paths.values():
        if source[-1] != ('sub','last','first'):
            raise ValueError('Unknown span length')
        terms['coverage'] = 'sum of CopyTo span lengths'
        terms['count'] = 'counter store after CopyTo'
    branches = set()
    for entry in entries:
        view = infer(methods,entry)
        if not view['required']:
            raise ValueError('Unknown consumer')
        condition = view.get('condition')
        if not condition or condition['firstComplete'] == condition['firstIncomplete']:
            continue
        # infer follows helper calls and validates the guard and both arms.
        # Lift the observed first sample comparison to every copy.
        for helper in condition['methods']:
            operands,_,_,_ = comparison(methods[helper])
            if 'length' in operands:
                branches.add(helper)
    if branches:
        terms['length'] = 'payload ldlen in '+', '.join(sorted(branches))
    return update,terms


def canonical(pairs,states):
    """Order equalities by operand names and move the corresponding bits with them."""
    columns = sorted((tuple(sorted(pair)),i) for i,pair in enumerate(pairs))
    keys = [pair for pair,_ in columns]
    if not keys or len(set(keys)) != len(keys) or any(
            len(pair) != 2 or pair[0] == pair[1] for pair in keys):
        raise ValueError('Expected distinct binary comparisons')
    rows = set()
    for state in states:
        if len(state) != len(keys) or set(state)-{'0','1'}:
            raise ValueError('Invalid truth assignment')
        rows.add(''.join(state[i] for _,i in columns))
    return keys,sorted(rows)


def render(pairs,states,position,counter):
    values = dict(coverage=f'(covered {position})',count=counter,length='(- end start)')
    tests = [f'(= {values[a]} {values[b]})' for a,b in pairs]
    arms = []
    for state in states:
        literals = [test if bit == '1' else f'(not {test})' for bit,test in zip(state,tests)]
        arms.append('(and '+' '.join(literals)+')')
    return '(or '+' '.join(arms)+')' if arms else 'false'


class Vocabulary:
    def __init__(self,terms,*,omit=()):
        self.pairs = [pair for pair in combinations(terms,2) if pair not in omit]
        self.states = [''.join(bits) for bits in product('01',repeat=len(self.pairs))]

    def encode(self,coverage,count,length):
        values = dict(coverage=coverage,count=count,length=length)
        return ''.join('1' if values[a] == values[b] else '0' for a,b in self.pairs)

    def relation(self,states,position,counter):
        pairs,rows = canonical(self.pairs,states)
        return render(pairs,rows,position,counter)

    def sample(self,replay,length):
        coverage = 0
        seed = {self.encode(0,0,length)}
        for step in replay['steps']:
            coverage += step['length']
            seed.add(self.encode(coverage,step['counter'],length))
        return seed


def derive(site,methods,entries,bounds,replay):
    if not entries or bounds != [4092,4100]:
        return dict(status='unknown')
    try:
        update,terms = extract(site,methods,entries)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        return dict(status='unknown')
    vocabulary = Vocabulary(terms)
    seed = vocabulary.sample(replay,bounds[1]-bounds[0])
    proof = close(update,seed,vocabulary.states,vocabulary.relation)
    return dict(terms=terms,predicates=[f'{a} == {b}' for a,b in vocabulary.pairs],**proof)


def experiment(report):
    children = report['children']
    results = {}
    for name,row in children['candidates'].items():
        sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]
        results[name] = {}
        for entry in ['SingleCopy','EitherWay']:
            result = derive(row['copySite'],report['methods'],[entry],children['recipe']['range'],sample)
            if result['status'] != 'inductive':
                raise ValueError(name)
            results[name][entry] = result
    return results


if __name__ == '__main__':
    print(json.dumps(experiment(json.loads((SOURCE/'parents-observed.json').read_text())),indent=2))
