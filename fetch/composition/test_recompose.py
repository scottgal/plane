import json
import unittest

from recompose import SOURCE, select


class RecompositionTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((SOURCE/'observed.json').read_text())
        self.recipe = json.loads((SOURCE/'recipe.json').read_text())
        self.rows = self.record['candidates']

    def test_recomposition(self):
        self.assertEqual(self.record['recipe'], self.recipe)
        self.assertEqual(self.record['previousHandoff'], 'refuted')
        self.assertEqual(select(self.recipe,self.rows), 'Capture')
        self.assertEqual(self.record['selected'], 'Capture')
        self.assertEqual(self.record['native']['outcomes'], self.rows['Capture']['outcomes'])
        self.assertEqual(self.record['native']['outcomes'], dict(
            stable='correct', wrongPin='rejected', delay='correct', beforeUse='correct'))

    def test_consumer_receives_publication_even_after_replacement(self):
        result = self.record['integration']
        self.assertEqual(result['published'], self.record['pin'])
        self.assertNotEqual(result['pathAfter'], result['published'])
        self.assertEqual(result['consumed'], result['published'])

    def test_reopen_is_unsafe(self):
        for name in ('CheckThenReopen', 'RecheckThenReopen'):
            self.assertEqual(self.rows[name]['outcomes']['beforeUse'], 'wrong bytes')
            self.assertIsNone(select(dict(self.recipe,contract='safe'),{name:self.rows[name]}))

    def test_delivery_cost(self):
        tight = dict(self.recipe,maxRetainedBytes=self.record['payloadBytes']-1)
        self.assertIsNone(select(tight,self.rows))
        self.assertEqual(select(dict(tight,contract='safe'),self.rows), 'VerifyAtUse')
        self.assertEqual(self.rows['VerifyAtUse']['outcomes']['delay'], 'rejected')

    def test_partial_or_invalid_results(self):
        row = self.rows['Capture']
        del row['outcomes']['beforeUse']
        self.assertIsNone(select(self.recipe,self.rows))
        row['outcomes']['beforeUse'] = 'correct'
        row['outcomes']['stable'] = 'rejected'
        self.assertIsNone(select(dict(self.recipe,contract='safe'),{'Capture':row}))
