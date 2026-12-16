import json
import unittest
from unittest.mock import patch

import compose
import cost
import cursor
import hybrid
from verify_mixed import workload


class HybridTests(unittest.TestCase):
    def test_cutovers_and_bad_slice(self):
        examples = list(hybrid.cases())
        self.assertEqual(len(examples),4144)
        self.assertEqual(cursor.compare(hybrid.assemble('slice'),examples),
                         dict(case=4,expected='0,3',actual='1,2'))
        for name in hybrid.WIDTHS:
            self.assertIsNone(cursor.compare(hybrid.assemble(name),examples))

    @patch('subprocess.run',side_effect=AssertionError('lookup must be offline'))
    def test_select_measured_source(self,_):
        report = json.loads(hybrid.RECORD.read_text())
        for row in report['batches']:
            mix = row['counts']
            query = workload(mix['early']/10,mix['late']/10,mix['unique']/10,n=row['size'])
            node,files = compose.resolve(query+' including hybrids')
            winner = min(row['observedNs'],key=row['observedNs'].get)
            choice = node['resolution']
            self.assertEqual(choice['implementation'],winner)
            self.assertEqual(choice['ranking'],'measuredBatch')
            self.assertEqual(files,hybrid.assemble(winner))
            self.assertEqual(choice['evidence'],'tested')
            if winner in hybrid.WIDTHS:
                self.assertNotIn('cursorEvidence',choice)
                self.assertNotIn('PairCursor.cs',files)

    def test_fallback_allocation_is_still_required(self):
        query = workload(100,0,0,n=1024,us=100,allocated=128)+' including hybrids'
        result,files = compose.resolve(query)
        self.assertIsNone(files)
        for name in hybrid.WIDTHS:
            self.assertEqual(result['resolution']['candidates'][name]['exceeded'],['allocation'])

    def test_stale_width_and_unseen_mix(self):
        query = workload(98,1,1)+' including hybrids'
        self.assertEqual(compose.resolve(query)[0]['resolution']['ranking'],'weightedEstimate')
        # Widths determine both the cutover cases and the generated code.
        with patch.dict(hybrid.WIDTHS,prefix4=3):
            with self.assertRaisesRegex(ValueError,'Stale performance evidence'):
                compose.resolve(query)
        original = hybrid.assemble
        def changed(name):
            files = original(name)
            if name == 'prefix4':
                files['Search.cs'] += ' '
            return files
        with patch('hybrid.assemble',side_effect=changed):
            with self.assertRaisesRegex(ValueError,'Changed measured client'):
                compose.resolve(query)

    def test_baseline_unchanged(self):
        goal = workload(90,5,5)
        before,_ = compose.resolve(goal)
        after,_ = compose.resolve(goal+' including hybrids')
        self.assertNotEqual(before['recipeHash'],after['recipeHash'])
        self.assertEqual(set(before['resolution']['candidates']),set(cost.NAMES))
        self.assertEqual(set(after['resolution']['candidates']),set(hybrid.NAMES))
