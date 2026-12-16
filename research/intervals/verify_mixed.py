import json
import unittest
from unittest.mock import patch

import compose
import cost
import prompt
from verify_cost import request


def workload(early,late,unique,n=128,us=5000,allocated=32768):
    return request(us,allocated,n)+f' with {early}% early, {late}% late and {unique}% unique'


class MixedTests(unittest.TestCase):
    def test_exact_percentages(self):
        self.assertEqual(prompt.parse(workload(99.6,0.2,0.2)),prompt.parse(workload('99.60','0.20','0.20')))
        for invalid in [(99,0,0),(100,1,0),(-1,1,100),(99.999,0,0.001)]:
            with self.assertRaises(ValueError):
                prompt.parse(workload(*invalid))

    @patch('subprocess.run',side_effect=AssertionError('offline selection only'))
    def test_mix_changes_winner(self,_):
        normal,_ = compose.resolve(workload(90,5,5))
        early,_ = compose.resolve(workload(99.9,0,0.1))
        self.assertNotEqual(normal['recipeHash'],early['recipeHash'])
        self.assertEqual(normal['resolution']['implementation'],'dictionary')
        self.assertEqual(early['resolution']['implementation'],'cursor')
        self.assertEqual(early['resolution']['ranking'],'measuredBatch')

    def test_prediction_disagreement_retained(self):
        goal = prompt.parse(workload(99.6,0.2,0.2))
        predicted,_ = cost.select(goal,use_batches=False)
        measured,_ = cost.select(goal)
        self.assertEqual(predicted['implementation'],'dictionary')
        self.assertEqual(measured['implementation'],'cursor')
        self.assertLess(measured['candidates']['cursor']['measuredBatchNs'],
                        measured['candidates']['dictionary']['measuredBatchNs'])

    def test_unseen_mix_and_hard_constraints(self):
        result,_ = compose.resolve(workload(99.99,0.01,0))
        self.assertEqual(result['resolution']['ranking'],'weightedEstimate')
        self.assertEqual(result['resolution']['implementation'],'cursor')
        denied,files = compose.resolve(workload(100,0,0,n=1024,us=100,allocated=128))
        self.assertIsNone(files)
        self.assertEqual(denied['resolution']['candidates']['cursor']['exceeded'],['time'])
        self.assertEqual(denied['resolution']['candidates']['dictionary']['exceeded'],['allocation'])
        self.assertIsNone(compose.resolve(workload(100,0,0,n=257))[1])

    def test_stale_batch_evidence(self):
        data = json.loads(cost.MIXED.read_text())
        data['batches'][0]['observedNs']['cursor'] = 0
        with patch('cost.MIXED') as source:
            source.read_text.return_value = json.dumps(data)
            with self.assertRaisesRegex(ValueError,'Stale mixed'):
                compose.resolve(workload(50,25,25,n=16))
