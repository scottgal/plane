"""Canonicalise relations over three integer terms by their equality partitions."""
from itertools import combinations, product
import json
from unittest.mock import patch

import induction
from discover import close
from induction import CommonObligations, SOURCE
from shared_refinement import fixtures
from vocabulary import Vocabulary, canonical, extract, render


TERMS = ('count','coverage','length')
PAIRS = tuple(combinations(TERMS,2))


def partitions():
    # Three values can have at most three distinct labels. Renaming them
    # cannot change a formula that observes equality alone.
    patterns = set()
    for labels in product(range(len(TERMS)),repeat=len(TERMS)):
        values = dict(zip(TERMS,labels))
        patterns.add(''.join('1' if values[a] == values[b] else '0' for a,b in PAIRS))
    return sorted(patterns)


PATTERNS = partitions()


def project(bits,columns):
    return ''.join(bits[i] for i in columns)


def accepted_patterns(pairs,states):
    keys,rows = canonical(pairs,states)
    source = [PAIRS.index(key) for key in keys]
    return {bits for bits in PATTERNS if project(bits,source) in rows}


def reduce_relation(pairs,states):
    accepted = accepted_patterns(pairs,states)
    # A projection is lossless iff no accepted and rejected assignments
    # collapse onto the same row. Use stable tie-breaking across vocabularies.
    for width in range(len(PAIRS)+1):
        for columns in combinations(range(len(PAIRS)),width):
            reduced = {project(bits,columns) for bits in accepted}
            if all(project(bits,columns) not in reduced for bits in PATTERNS if bits not in accepted):
                return [PAIRS[i] for i in columns],sorted(reduced)
    raise ValueError('No lossless projection')


class SemanticVocabulary(Vocabulary):
    def relation(self,states,position,counter):
        pairs,rows = reduce_relation(self.pairs,states)
        if not pairs:
            return 'true' if rows else 'false'
        return render(pairs,rows,position,counter)


def compare(encoding):
    rows,methods,_ = fixtures()
    parents = json.loads((SOURCE/'parents-observed.json').read_text())
    rows['catchUp'] = parents['children']['candidates']['catchUp']
    rows['direct'] = parents['children']['candidates']['direct']
    common = CommonObligations()
    results = {}
    with patch('induction.solve',wraps=induction.solve) as solver:
        for name,row in rows.items():
            update,terms = extract(row['copySite'],methods,['SingleCopy'])
            # The first reader uses the two completion predicates. The
            # other readers independently discover their full relations.
            omit = [('coverage','count')] if name == 'remaining' else []
            vocab = encoding(terms,omit=omit)
            sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]
            before,hits = solver.call_count,len(common.hits)
            with common.reader():
                proof = close(update,vocab.sample(sample,8),vocab.states,vocab.relation,common=common)
            expected = {k for k,v in row['contracts'].items() if v['status'] == 'proved'}
            if proof['status'] != 'inductive' or set(proof['guarantees']) != expected:
                raise ValueError('Disagreement with bounded checks for '+name)
            results[name] = dict(states=proof['states'],guarantees=proof['guarantees'],
                                 queries=solver.call_count-before,hits=len(common.hits)-hits)
        return dict(totalQueries=solver.call_count,readers=results)


def experiment():
    return dict(structural=compare(Vocabulary),semantic=compare(SemanticVocabulary))


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))
