import json
import unittest
from unittest.mock import patch

from phases import SOURCE, experiment, first_mask, fixtures, index_readers, lookup
from retrieve import lookup as original_lookup


class PhaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows,cls.methods = fixtures()
        cls.target = json.loads((SOURCE/'later-early.json').read_text())
        cls.rows['laterEarly'] = cls.target
        cls.index = index_readers(cls.rows)

    def test_only_recovers_one_reader_for_the_affected_consumer(self):
        results = experiment(self.rows,self.methods)
        self.assertEqual(results,json.loads((SOURCE/'phases-observed.json').read_text()))
        history = {}
        for (_,overall),names in self.index.items():
            history.setdefault(overall,[]).extend(names)
        with patch('induction.solve',side_effect=AssertionError('Unexpected solver call')):
            for key,result in results['queries'].items():
                entries = key.split('+')
                old = original_lookup(history,self.methods,entries)['matches']
                self.assertEqual(old,result['previous'])
                expected = sorted(old+(['laterEarly'] if key == 'SingleCopy' else []))
                self.assertEqual(lookup(self.index,self.methods,entries)['matches'],expected)
            self.assertEqual(lookup(self.index,self.methods,['Unsupported'])['status'],'unknown')

    def test_observed_consumers_and_counterexample(self):
        cases = {tuple(r['plan']):r for r in self.target['replays']}
        plan = tuple(self.target['contracts']['perCopy']['plan'])
        for replay in cases.values():
            steps = replay['steps']
            self.assertEqual(steps[0]['length'],steps[0]['counter'])
            self.assertEqual(steps[-1]['counter'],8)
            self.assertEqual(replay['actual'],replay['expected'])
            decision = replay['expected'] if steps[0]['length'] == 8 else 'withheld'
            self.assertEqual(replay['parents']['SingleCopy'],[decision,'-'])
        self.assertEqual(cases[plan]['steps'][1]['counter'],8)
        self.assertLess(sum(s['length'] for s in cases[plan]['steps'][:2]),8)
        self.assertEqual(cases[4093,1,1,5]['parents']['History'][1],'1,8,3,8')

    def test_first_copy_alone_cannot_establish_final_delivery(self):
        # 24 allows exact counts, 31 also allows a missed completion.
        self.assertEqual(lookup({(24,31):['bad']},self.methods,['SingleCopy'])['matches'],[])
        with patch('phases.ask',return_value='unknown'):
            self.assertIsNone(first_mask(self.target))
        with patch('phases.first_mask',return_value=31):
            self.assertEqual(index_readers({'laterEarly':self.target}),{})
