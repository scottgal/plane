import json
import unittest
from unittest.mock import patch

from refine import SOURCE, experiment, extract, refine


class RefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((SOURCE/'parents-observed.json').read_text())
        cls.rows = cls.report['children']['candidates']
        cls.results = experiment(cls.report)

    def test_agrees_with_independent_bounded_checks(self):
        self.assertEqual(self.results,json.loads((SOURCE/'refinement-observed.json').read_text()))
        for name,result in self.results.items():
            bounded = self.rows[name]['contracts']['firstComplete']
            self.assertEqual(result['status'],bounded['status'])
            if result['status'] == 'counterexample':
                self.assertEqual(result['replay']['plan'],bounded['plan'])

    def test_only_refines_spurious_failures_then_removes_seed(self):
        proof = self.results['completionOnly']
        first,second,last = proof['trace']
        self.assertEqual(first['possible'],['early','late'])
        self.assertEqual(first['firstOverlap'],{'early':'unsat','late':'unsat'})
        self.assertEqual(second['predicates'],['coverage == count','count == length'])
        self.assertEqual(second['possible'],['late'])
        self.assertEqual(last['guarantees'],['finalOutput','firstComplete'])
        self.assertEqual(proof['retained'],['coverage == length','count == length'])
        self.assertEqual(self.results['direct']['retained'],['coverage == count'])

    def test_real_failures_stop_before_refinement(self):
        for name,kind,covered,count in [('catchUp','late',8,7),('finalise','early',2,8)]:
            result = self.results[name]
            step, = result['trace']
            self.assertEqual(step['firstOverlap'][kind],'sat')
            self.assertEqual(result['kind'],kind)
            self.assertEqual((result['replay']['covered'],result['replay']['count']),(covered,count))
            self.assertNotIn('retained',result)

    def test_inconclusive_or_missing_evidence(self):
        row = self.rows['completionOnly']
        def run(entry='SingleCopy'):
            return refine(row['copySite'],self.report['methods'],entry,[4092,4100],row['replays'][0])
        for entry in ('History','EitherWay','Missing'):
            self.assertEqual(run(entry)['status'],'unknown')
        with patch('refine.ask',return_value='unknown'):
            self.assertEqual(run()['status'],'unknown')
        update,terms = extract(row['copySite'],self.report['methods'],['SingleCopy'])
        del terms['length']
        with patch('refine.extract',return_value=(update,terms)):
            self.assertEqual(run()['status'],'unknown')
