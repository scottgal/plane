import json
import unittest
from unittest.mock import patch

from contracts import SOURCE, implication
from implications import experiment
from parents import choose_shared


class ImplicationTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((SOURCE/'parents-observed.json').read_text())
        self.recipe = self.report['children']['recipe']
        self.rows = self.report['children']['candidates']

    def test_matrix_and_replay(self):
        result = experiment(self.report)
        self.assertEqual(result,json.loads((SOURCE/'implications-observed.json').read_text()))
        order = ['finalOutput','firstComplete','perCopy']
        for i,premise in enumerate(order):
            for j,target in enumerate(order):
                if i != j:
                    proof = result['implications'][premise][target]
                    self.assertEqual(proof['status'],'proved' if i > j else 'counterexample')
        replay = result['reverseReplay']
        self.assertEqual([(s['length'],s['counter']) for s in replay['steps']],[(1,0),(7,8)])
        self.assertEqual(result['missingDecision']['support']['direct']['firstComplete'],'perCopy')
        self.assertIsNone(result['missingHistory']['selected'])

    def test_recheck_premise_without_checking_missing_target(self):
        row = self.rows['direct']
        row['contracts'] = {'perCopy':row['contracts']['perCopy']}
        def choose():
            return choose_shared(self.report['methods'],['SingleCopy','History'],
                                 self.recipe,{'direct':row},derive=True)['selected']
        from contracts import check
        with patch('contracts.check',wraps=check) as calls:
            self.assertEqual(choose(),'direct')
            calls.assert_called_once_with(row['copySite'],self.recipe['range'],'perCopy')
        with patch('parents.implication',return_value=dict(status='unknown')):
            self.assertIsNone(choose())
        row['contracts']['firstComplete'] = dict(status='counterexample')
        self.assertIsNone(choose())
        del row['contracts']['firstComplete']
        row['copySite'] = self.rows['completionOnly']['copySite']
        self.assertIsNone(choose())

    def test_unknown_assumptions(self):
        for bounds,source,target in [([0,8],'perCopy','firstComplete'),
                                     ([4092,4100],None,'firstComplete'),
                                     ([4092,4100],'perCopy','other')]:
            self.assertEqual(implication(bounds,source,target)['status'],'unknown')
        with patch('contracts.solve',return_value='unknown'):
            self.assertEqual(implication([4092,4100],'perCopy','firstComplete')['status'],'unknown')
