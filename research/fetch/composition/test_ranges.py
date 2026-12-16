import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from recompose import SOURCE, extract, qualifies, render, select


class RangeTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((SOURCE/'range-results.json').read_text())
        self.rows = self.report['candidates']
        self.recipe = json.loads((SOURCE/'ranges.json').read_text())

    def test_order_and_offset_are_separate_from_coverage(self):
        for name in ('Shifted','Reversed'):
            row = self.rows[name]
            self.assertTrue(row['flow']['covered'])
            self.assertFalse(qualifies(self.recipe,row))
            self.assertEqual(row['outcomes']['stable'],'wrong bytes')
        self.assertEqual(self.rows['Shifted']['flow']['returnedRange']['start'],5)
        self.assertTrue(self.rows['Reversed']['flow']['returnedRange']['reversed'])

    def test_alias_boundary(self):
        for name, valid in [('Inside',False), ('Outside',True)]:
            row = self.rows[name]
            self.assertEqual(row['flow']['covered'], valid)
            self.assertEqual(qualifies(self.recipe,row), valid)
            self.assertEqual(row['outcomes']['stable'], 'correct' if valid else 'wrong bytes')
        row = self.rows['Outside']
        self.assertFalse(qualifies(dict(self.recipe,maxRetainedBytes=7),row))
        self.assertFalse(qualifies(self.recipe,dict(row,payloadBytes=12)))

    def test_nested(self):
        row = self.rows['Nested']
        self.assertEqual(row['flow']['returnedRange'],dict(start=4,end=12,reversed=False))
        self.assertEqual(row['flow']['retainedLengths'],[8])
        self.assertEqual(select(self.recipe,{'Nested':row}), 'Nested')
        self.assertFalse(qualifies(dict(self.recipe,range=[4,13]),row))
        self.assertFalse(qualifies(json.loads((SOURCE/'recipe.json').read_text()),row))

    def test_partial_pin_and_unsupported_slices(self):
        source = render('Outside').replace('Matches(data)', 'Matches(data[4..12])')
        with TemporaryDirectory() as folder:
            path = Path(folder)/'Program.cs'
            path.write_text(source)
            flow = extract(path,'handoff')
            self.assertTrue(flow['covered'])
            self.assertTrue(flow['sameContent'])
            self.assertFalse(qualifies(self.recipe, dict(self.rows['Outside'],flow=flow,source=flow['sha256'])))
            for substitute, status in [('3..12','recognised'), ('4..13','recognised'),
                                       ('4..^1','unknown'), ('4..4','unknown')]:
                path.write_text(source.replace('var part = data[4..12]', f'var part = data[{substitute}]'))
                result = extract(path,'handoff')
                self.assertEqual(result['status'],status)
                self.assertFalse(result.get('covered',False))

    def test_native(self):
        self.assertEqual(self.recipe,self.report['recipe'])
        self.assertEqual(select(self.recipe,self.rows),'Outside')
        self.assertEqual(self.report['selected'],'Outside')
        self.assertEqual(self.report['native']['outcomes'],dict(
            stable='correct',wrongPin='rejected',delay='correct',beforeUse='correct'))
        record = self.report['integration']
        self.assertEqual(record['consumed'],record['requested'])
        self.assertNotEqual(record['consumed'],record['published'])
        self.assertNotEqual(record['published'],record['pathAfter'])
