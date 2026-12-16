import json
import unittest

from run import HERE, LEAVES, aggregate


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.runs = json.loads((HERE/'observed.json').read_text())['runs']

    def test_component_proofs_do_not_establish_composition(self):
        for name, record in self.runs.items():
            checks = record['checks']
            self.assertTrue(all(checks[k] == 'proved' for k in LEAVES))
            self.assertEqual(checks['FromContracts'], 'proved')
            self.assertEqual(aggregate(checks), record['groups'])
            self.assertEqual(record['groups']['fetchDecision'],
                             'proved' if name == 'original' else 'refuted')

    def test_missing_child_or_connection(self):
        checks = self.runs['original']['checks']
        for key in checks:
            incomplete = checks.copy()
            del incomplete[key]
            self.assertEqual(aggregate(incomplete)['fetchDecision'], 'unknown', key)
            incomplete[key] = 'skipped'
            self.assertEqual(aggregate(incomplete)['fetchDecision'], 'unknown', key)

    def test_counterexample_survives_missing_evidence_elsewhere(self):
        checks = self.runs['ignoreDigest']['checks']
        del checks['Step']
        self.assertEqual(aggregate(checks)['reader'], 'unknown')
        self.assertEqual(aggregate(checks)['fetchDecision'], 'refuted')


if __name__ == '__main__':
    unittest.main()
