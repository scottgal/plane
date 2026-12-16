import json
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory

from recompose import SOURCE, extract, render, select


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

    def test_aliases_share_one_retained_array(self):
        alias = self.rows['Alias']
        flow = alias['flow']
        self.assertEqual(flow['verified'], flow['returned'])
        self.assertEqual(flow['retainedArrays'], 1)
        self.assertEqual(flow['writesAfterCheck'], [])
        self.assertEqual(select(self.recipe, {'Alias':alias}), 'Alias')
        self.assertEqual(alias['outcomes'], self.rows['Capture']['outcomes'])

    def test_same_identity_does_not_imply_unchanged_content(self):
        row = self.rows['MutateAlias']
        flow = row['flow']
        self.assertEqual(flow['verified'], flow['returned'])
        self.assertTrue(flow['writesAfterCheck'])
        self.assertFalse(flow['sameSnapshot'])
        self.assertEqual(row['outcomes']['stable'], 'wrong bytes')
        # Even perfect-looking runtime results cannot overrule the observed write.
        row['outcomes'] = self.rows['Capture']['outcomes']
        self.assertIsNone(select(self.recipe, {'MutateAlias':row}))

    def test_source_identity_and_missing_analysis(self):
        row = self.rows['Capture']
        row['source'] = 'stale'
        self.assertIsNone(select(self.recipe, {'Capture':row}))
        row['flow'] = {'status':'unknown'}
        self.assertIsNone(select(self.recipe, {'Capture':row}))

    def test_analyse_renamed_aliases_and_unknown_effects(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/'Program.cs'
            source = render('Alias').replace('original','payload').replace('checkedBytes','first')
            path.write_text(source)
            self.assertTrue(extract(path,'handoff')['sameSnapshot'])
            for effect in ['Array.Clear(payload);', 'payload = File.ReadAllBytes(path);',
                           'if (payload.Length == 0) return null;']:
                path.write_text(source.replace('beforeUse();', effect + ' beforeUse();'))
                self.assertEqual(extract(path,'handoff')['status'], 'unknown')

    def test_partial_or_invalid_results(self):
        row = self.rows['Capture']
        del row['outcomes']['beforeUse']
        self.assertIsNone(select(self.recipe,{'Capture':row}))
        row['outcomes']['beforeUse'] = 'correct'
        row['outcomes']['stable'] = 'rejected'
        self.assertIsNone(select(dict(self.recipe,contract='safe'),{'Capture':row}))
