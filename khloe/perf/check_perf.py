from copy import deepcopy
import json
import unittest

from evidence import HERE, evaluate

REQUEST = json.loads((HERE/'budget.json').read_text())
REPORTS = json.loads((HERE/'observations.json').read_text())


class EvidenceTests(unittest.TestCase):
    def test_example(self):
        out = evaluate(REQUEST, REPORTS)
        self.assertEqual(out['Narrow']['status'], 'within observed budget')
        self.assertEqual(out['Wide']['reasons'], ['allocation'])
        self.assertEqual(out['Source']['reasons'], ['allocation'])

    def test_changed_request(self):
        for changed in [dict(size=4097), dict(workload='network'),
                        dict(environment=dict(REQUEST['environment'], RuntimeVersion='different'))]:
            output = evaluate(dict(REQUEST, **changed), REPORTS)
            self.assertTrue(all(row['status'] == 'unknown' for row in output.values()))

    def test_stale_or_missing(self):
        for key in ('inputs', 'code', 'environment'):
            reports = deepcopy(REPORTS)
            reports[0][key] = {}
            self.assertEqual(evaluate(REQUEST, reports)['Narrow']['status'], 'unknown')
        self.assertEqual(evaluate(REQUEST, REPORTS[:1]*2)['Narrow']['status'], 'unknown')
        reports = deepcopy(REPORTS)
        reports[0]['rows'][0]['iterationMeansNs'] = [float('nan')]*3
        self.assertEqual(evaluate(REQUEST, reports)['Source']['status'], 'unknown')

    def test_time_budget(self):
        out = evaluate(dict(REQUEST,maxMedianNs=1), REPORTS)
        self.assertEqual(out['Narrow']['reasons'], ['time'])
        self.assertEqual(out['Wide']['reasons'], ['allocation','time'])


if __name__ == '__main__':
    unittest.main()
