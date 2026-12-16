import json
import unittest
from unittest.mock import patch

from predict import SOURCE, coefficient, experiment, measure, route


class PredictionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(name):
            return json.loads((SOURCE/name).read_text())
        cls.report = load('parents-observed.json')
        cls.records = load('strategies.json')
        cls.rows = load('predict-readers.json')
        cls.results = experiment(cls.rows,cls.records,cls.report['methods'])

    def test_target_builds_and_accounting(self):
        self.assertEqual(self.results,json.loads((SOURCE/'predict-observed.json').read_text()))
        sources = {record['source'] for record in self.records}
        for name,row in self.rows.items():
            self.assertNotIn(row['binary'],sources)
            self.assertEqual(set(row['proofs'].values()),{'proved'})
            self.assertEqual(row['contracts']['firstComplete']['status'],'proved')
            self.assertEqual(row['contracts']['perCopy']['status'] == 'proved',name != 'remaining')
            for trial in row['replays']:
                self.assertEqual(trial['actual'],trial['expected'])
            for mode,result in self.results[name].items():
                self.assertEqual(result['routingQueries'],int(mode == 'step'))
                self.assertEqual(result['status'],'proved')

    def test_dependence_can_mislead(self):
        self.assertEqual(coefficient(('add','copied',('sub','last','copied'))),0)
        self.assertEqual(coefficient(('sub','copied',('sub','last','first'))),1)
        position = self.results['position']
        self.assertGreater(position['dependency']['totalQueries'],position['cold']['totalQueries'])
        for trials in self.results.values():
            best = min(t['totalQueries'] for t in trials.values())
            self.assertEqual(trials['step']['totalQueries'],best+1)

    def test_prediction_inconclusive_or_wrong(self):
        site = self.rows['remaining']['copySite']
        with patch('predict.ask',return_value='unknown'):
            self.assertEqual(route('step',self.records,site),[])
        for name in ['catchUp','finalise']:
            row = self.report['children']['candidates'][name]
            result = measure('step',self.records,row,self.report['methods'])
            self.assertEqual(result['status'],'counterexample')
