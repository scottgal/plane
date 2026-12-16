import json
from itertools import permutations, product
import unittest

from induction import SOURCE, ask
from normalise_relations import experiment
from vocabulary import Vocabulary, canonical, render


class NormalisationTests(unittest.TestCase):
    def test_all_predicate_and_operand_orders(self):
        original = Vocabulary(['coverage','count','length'])
        layouts = 0
        differences = set()
        for pairs in permutations(original.pairs):
            for reverse in product([False,True],repeat=3):
                layout = [pair[::-1] if flip else pair for pair,flip in zip(pairs,reverse)]
                layouts += 1
                for bits in original.states:
                    assignment = {frozenset(pair):bit for pair,bit in zip(original.pairs,bits)}
                    local = ''.join(assignment[frozenset(pair)] for pair in layout)
                    expected = original.relation([bits],'offset','copied')
                    keys,rows = canonical(layout,[local])
                    normal = render(keys,rows,'offset','copied')
                    self.assertEqual(normal,expected)
                    raw = render(layout,[local],'offset','copied')
                    differences.add(f'(xor {raw} {normal})')
        self.assertEqual(layouts,48)
        self.assertEqual(len(differences),384)
        self.assertEqual(ask('(or '+' '.join(sorted(differences))+')'),'unsat')

    def test_early_and_late_remain_distinct(self):
        vocab = Vocabulary(['coverage','count','length'])
        early = vocab.encode(2,8,8)
        late = vocab.encode(8,7,8)
        def relation(*states):
            return vocab.relation(states,'offset','copied')
        self.assertEqual(relation(early,late,early),relation(late,early))
        self.assertEqual(ask(relation(early)),'sat')
        self.assertEqual(ask(relation(late)),'sat')
        self.assertEqual(ask(relation(early),relation(late)),'unsat')
        self.assertEqual(ask(relation()),'unsat')

    def test_invalid_assignments_are_rejected(self):
        pair = ('coverage','count')
        for pairs,bits in [([pair],'10'),([pair],'X'),([pair,pair[::-1]],'01'),
                           ([('count','count')],'1'),([], '')]:
            with self.assertRaises(ValueError):
                canonical(pairs,[bits])

    def test_renormalising_recovers_shared_answers(self):
        results = experiment()
        self.assertEqual(results,json.loads((SOURCE/'normalisation-observed.json').read_text()))
        self.assertEqual(results['same'],results['reorderedCanonical'])
        raw = results['reorderedRaw']
        normal = results['reorderedCanonical']
        self.assertGreater(raw['queries'],normal['queries'])
        for trial in results.values():
            self.assertEqual(trial['readers']['finalise']['failure'],'early')
            self.assertEqual(trial['readers']['catchUp']['failure'],'late')
