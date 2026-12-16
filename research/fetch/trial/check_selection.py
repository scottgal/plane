import json
import unittest

from select_client import HERE, select


class SelectionTests(unittest.TestCase):
    def setUp(self):
        self.request = json.loads((HERE/'budget.json').read_text())
        self.report = json.loads((HERE/'observed.json').read_text())

    def choose(self, **limits):
        self.request['limits'].update(limits)
        return select(self.request, self.report)

    def test_change_budget(self):
        self.assertEqual(self.choose()['width'], 4096)
        self.assertEqual(self.choose(allocatedBytes=12288)['width'], 8192)

    def test_impossible(self):
        for key in self.request['limits']:
            self.assertEqual(self.choose(**{key: 1})['status'], 'over budget')
            self.request['limits'][key] = 10000000

    def test_invalid_evidence(self):
        row = self.report['candidates'][0]
        for key, wrong in [('source', 'stale'), ('proved', []), ('samples', []),
                           ('samples', [[1, float('nan')]] * 30)]:
            original = row[key]
            row[key] = wrong
            self.assertEqual(self.choose()['status'], 'unknown')
            row[key] = original

    def test_different_target_or_inputs(self):
        self.report['target']['cpu'] = 'other'
        self.assertEqual(self.choose()['status'], 'unknown')
        self.report['target'] = self.request['target']
        self.report['inputs'] = {}
        self.assertEqual(self.choose()['status'], 'unknown')


if __name__ == '__main__':
    unittest.main()
