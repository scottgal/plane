import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from recompose import SOURCE, extract, qualifies, render, select


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads((SOURCE/'view-results.json').read_text())
        self.rows = self.record['candidates']
        self.recipe = json.loads((SOURCE/'views.json').read_text())
        self.size = 10 * 1024 * 1024

    def test_backing_storage_matches_runtime(self):
        self.assertEqual(self.record['payloadBytes'], self.size)
        for name, row in self.rows.items():
            copied = name == 'CopyEight'
            probe = row['probe']
            self.assertEqual(probe['length'], 8)
            self.assertEqual(probe['offset'], 0 if copied else 4)
            self.assertEqual(probe['backingBytes'], 8 if copied else self.size)
            self.assertEqual(row['flow']['retainedLengths'], [8] if copied else [None])

    def test_selection(self):
        self.assertEqual(self.record['recipe'], self.recipe)
        self.assertEqual(select(self.recipe,self.rows), 'CopyEight')
        self.assertEqual(self.record['selected'], 'CopyEight')
        self.assertIsNone(select(dict(self.recipe,maxRetainedBytes=7),self.rows))
        self.assertEqual(select(dict(self.recipe,maxRetainedBytes=self.size-1),self.rows),'CopyEight')
        self.assertEqual(select(dict(self.recipe,maxRetainedBytes=self.size),self.rows),'View')
        self.assertEqual(self.record['fullBudget'], 'View')
        self.assertEqual(self.record['native']['outcomes'],self.rows['CopyEight']['outcomes'])
        self.assertEqual(self.record['integration']['requested'],self.record['integration']['consumed'])

    def test_read_only_view_observes_alias_writes(self):
        relaxed = dict(self.recipe,maxRetainedBytes=self.size)
        for name in ('ViewInside','ViewOutside','CopyEight'):
            valid = name != 'ViewInside'
            row = self.rows[name]
            self.assertEqual(qualifies(relaxed,row), valid)
            self.assertEqual(row['outcomes']['stable'], 'correct' if valid else 'wrong bytes')
            self.assertEqual(row['outcomes']['wrongPin'], 'rejected')

    def test_retention_tracks_storage_across_view_aliases(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Program.cs'
            source = render('View').replace('delay();', 'var second = part; delay();')
            path.write_text(source.replace('return part.ToArray();', 'return second.ToArray();'))
            flow = extract(path,'handoff')
            self.assertEqual(flow['retainedLengths'], [None])
            self.assertTrue(flow['covered'])
            path.write_text(source.replace('delay();', 'var copy = second.ToArray(); delay();')
                            .replace('return part.ToArray();','return copy;'))
            self.assertEqual(extract(path,'handoff')['retainedLengths'],[8])

    def test_unknown_views(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Program.cs'
            for changed in ['data, 4, data.Length - 4', 'data, 4, 0', 'data, 4, 2147483647']:
                path.write_text(render('View').replace('data, 4, 8', changed))
                self.assertEqual(extract(path,'handoff')['status'],'unknown')
