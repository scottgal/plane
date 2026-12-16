from itertools import combinations
import json
import unittest

from contracts import solve
from semantic import PAIRS, PATTERNS, SemanticVocabulary, SOURCE, TERMS, experiment, reduce_relation
from vocabulary import Vocabulary


class SemanticTests(unittest.TestCase):
    def test_all_relations_against_unconstrained_integers(self):
        # Leave the three terms independent of the reader's reachability
        # assumptions so the equivalence check also covers unlikely states.
        script = ['(set-logic QF_LIA)','(declare-const progress Int)',
                  '(declare-const count Int)','(declare-const length Int)',
                  '(define-fun covered ((p Int)) Int progress)',
                  '(define-fun start () Int 0)','(define-fun end () Int length)']
        classes = set()
        for width in (1,2,3):
            for pairs in combinations(PAIRS,width):
                omit = set(PAIRS)-set(pairs)
                raw = Vocabulary(TERMS,omit=omit)
                reduced = SemanticVocabulary(TERMS,omit=omit)
                differences = []
                for mask in range(1 << len(raw.states)):
                    states = [s for i,s in enumerate(raw.states) if mask & (1 << i)]
                    original = raw.relation(states,'0','count')
                    normal = reduced.relation(states,'0','count')
                    classes.add(normal)
                    differences.append(f'(xor {original} {normal})')
                script.extend(['(push 1)','(assert (or '+' '.join(differences)+'))',
                               '(check-sat)','(pop 1)'])
        self.assertEqual(solve('\n'.join(script)+'\n').split(),['unsat']*7)
        self.assertEqual(len(PATTERNS),5)
        self.assertEqual(len(classes),32)

    def test_drop_only_irrelevant_comparisons(self):
        full = SemanticVocabulary(['coverage','count','length'])
        two = SemanticVocabulary(['coverage','count','length'],omit=[('coverage','count')])
        decision = two.relation(['00','11'],'offset','copied')
        self.assertEqual(decision,full.relation(['000','100','111'],'offset','copied'))
        exact = ['100','111']
        self.assertNotEqual(decision,full.relation(exact,'offset','copied'))
        self.assertEqual(reduce_relation(full.pairs,exact),([('count','coverage')],['1']))
        for failure in ('001','010'):
            self.assertNotEqual(decision,full.relation(['000','100','111',failure],'offset','copied'))
        self.assertNotEqual(full.relation(['001'],'offset','copied'),
                            full.relation(['010'],'offset','copied'))
        with self.assertRaises(ValueError):
            reduce_relation([('count','other')],['1'])

    def test_replay_shares_only_equivalent_answers(self):
        results = experiment()
        self.assertEqual(results,json.loads((SOURCE/'semantic-observed.json').read_text()))
        for name,trial in results['semantic']['readers'].items():
            previous = results['structural']['readers'][name]
            self.assertEqual(trial['states'],previous['states'])
            self.assertEqual(trial['guarantees'],previous['guarantees'])
            self.assertEqual(trial['hits']-previous['hits'],5 if name == 'pendingOne' else 0)
