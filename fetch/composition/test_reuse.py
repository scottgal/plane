import json
import unittest
from unittest.mock import patch

import induction
from induction import SOURCE, prove_counter
from reuse import StepQuery, experiment, verify


class ReuseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(name):
            return json.loads((SOURCE/name).read_text())
        cls.rows = load('predict-readers.json')
        cls.report = load('parents-observed.json')
        cls.records = load('strategies.json')
        cls.bounds = [4092,4100]
        cls.site = cls.rows['accumulate']['copySite']

    def test_only_repeated_step_saved(self):
        results = experiment(self.rows,self.report['methods'],self.records)
        self.assertEqual(results,json.loads((SOURCE/'reuse-observed.json').read_text()))
        for name,trials in results.items():
            repeat,reuse = trials['repeat'],trials['reuse']
            expected = int(name != 'remaining')
            self.assertEqual(reuse['hits'],expected)
            self.assertEqual(repeat['totalQueries']-reuse['totalQueries'],expected)
            if expected:
                self.assertEqual(reuse['checks'],dict.fromkeys(['base','step','exit'],'proved'))
                self.assertEqual(reuse['consumer'],'unsat')
            else:
                self.assertEqual(reuse['path'],'refine')

    def test_scope_and_one_time_use(self):
        query = StepQuery()
        self.assertEqual(query.predict(self.site,self.bounds),'unsat')
        for site,bounds in [(self.site,[0,8]),(self.rows['position']['copySite'],self.bounds),
                            (self.rows['remaining']['copySite'],self.bounds)]:
            result = prove_counter(site,bounds,query=query.verify)
            self.assertEqual(query.hits,0)
            self.assertEqual(result['status'],'proved' if site != self.rows['remaining']['copySite'] else 'failed')
        with patch('induction.MODEL',induction.MODEL+'\n'):
            prove_counter(self.site,self.bounds,query=query.verify)
            self.assertEqual(query.hits,0)
        for expected in (5,6):
            with patch('induction.solve',wraps=induction.solve) as solver:
                self.assertEqual(prove_counter(self.site,self.bounds,query=query.verify)['status'],'proved')
                self.assertEqual(solver.call_count,expected)

    def test_unknown_and_failed_predictions_cannot_prove_a_step(self):
        query = StepQuery()
        query.predict(self.site,self.bounds)
        with patch('induction.solve',return_value='unknown'):
            self.assertEqual(query.predict(self.site,self.bounds),'unknown')
        self.assertIsNone(query.proved)
        self.assertEqual(query.predict(self.rows['remaining']['copySite'],self.bounds),'sat')
        self.assertIsNone(query.proved)
        for name,kind in [('catchUp','late'),('finalise','early')]:
            row = self.report['children']['candidates'][name]
            outcome = verify(row,self.report['methods'],'SingleCopy',self.bounds,self.records,reuse=True)
            self.assertEqual((outcome['status'],outcome['failure'],outcome['hits']),('counterexample',kind,0))

    def test_completion_still_requires_each_independent_check(self):
        answers = ['unsat','sat','unsat','sat','sat','unsat','unsat']
        for index in range(1,len(answers)):
            altered = answers.copy()
            altered[index] = 'unknown'
            with patch('induction.solve',side_effect=altered):
                outcome = verify(self.rows['accumulate'],self.report['methods'],'SingleCopy',
                                 self.bounds,self.records,reuse=True)
                self.assertEqual(outcome['status'],'unknown')
