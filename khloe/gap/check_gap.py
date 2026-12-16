import json
import unittest

from lookup import HERE, RECIPE, search
from reuse import resolve


class GapTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((HERE/'observed.json').read_text())

    def test_before_generation(self):
        hits = search(RECIPE['query'], history_only=True)
        self.assertEqual({r['method'] for r in hits}, {'StrictMutant', 'MissingInvariant', 'WithinDomain'})
        self.assertEqual(search('visibility', 'proved'), [])
        self.assertEqual(search('visibility', 'skipped')[0]['method'], 'NoLeak')

    def test_after_generation(self):
        self.assertIn('CoderPlain', resolve(RECIPE, self.report))
        failures = search('negative', 'refuted')
        self.assertEqual({r['method'] for r in failures}, {'SmallPlain','SmallEvidence'})
        self.assertTrue(all(r['replay'].startswith('confirmed') for r in failures))

    def test_stale(self):
        self.assertIsNone(resolve(dict(RECIPE, contract='Reject equality'), self.report))
        self.report['inputs'] = {}
        self.assertIsNone(resolve(RECIPE, self.report))

    def test_missing_or_changed_evidence(self):
        for row in self.report['checks']:
            if row['method'] == 'CoderPlain':
                row['mismatches'] = 1
            if row['method'] == 'CoderEvidence':
                row['expression'] = 'false'
        self.assertIsNone(resolve(RECIPE, self.report))


if __name__ == '__main__':
    unittest.main()
