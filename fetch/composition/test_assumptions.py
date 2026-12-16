import json
import unittest

from assumptions import DEPENDENTS, VERSIONS, assess, clean, digest, update
from run import HERE


class AssumptionTests(unittest.TestCase):
    def setUp(self):
        report = json.loads((HERE/'assumptions.json').read_text())
        self.steps = report['steps']
        self.checks = report['checks']
        self.good = self.steps['freshObservation']

    def test_same_assembly_and_scoped_invalidation(self):
        expected = dict(immediate='supported', strongerRequirement='unknown',
                        changedBeforeRead='refuted', differentTrial='unknown',
                        freshObservation='supported', withdrawn='unknown')
        self.assertEqual(len({s['required']['assembly'] for s in self.steps.values()}), 1)
        previous = None
        for name, status in expected.items():
            step = self.steps[name]
            required, evidence = step['required'], step['evidence']
            self.assertEqual(required['contract'], digest(VERSIONS[required['version']].encode()))
            states, dirty = update(previous, required, evidence, self.checks)
            self.assertEqual(states, step['states'])
            self.assertEqual(states, clean(required, evidence, self.checks))
            self.assertEqual(dirty, step['recomputed'])
            for parent in ('handoff','importInput','archiveInput'):
                self.assertEqual(states[parent], status)
            self.assertEqual(states['publicationOnly'], 'proved')
            if previous:
                self.assertEqual(set(dirty), set(DEPENDENTS)-{'publicationOnly'})
                self.assertEqual(step['reusedIL'], len(self.checks))
            previous = states

    def test_cannot_borrow_support_or_counterexample(self):
        for case in ('freshObservation','changedBeforeRead'):
            step = self.steps[case]
            for key in ('assembly','trial','version','contract','expected'):
                scope = dict(step['required'], **{key:'other'})
                self.assertEqual(assess(scope, step['evidence']), 'unknown')

    def test_partial_observation(self):
        scope = self.good['required']
        incomplete = dict(self.good['evidence'])
        del incomplete['consumer']
        self.assertEqual(assess(scope, incomplete), 'unknown')
        incomplete['first'] = digest(b'wrong')
        self.assertEqual(assess(scope, incomplete), 'refuted')

    def test_observation_cannot_replace_proof(self):
        for status in ('refuted','unknown'):
            checks = dict(self.checks, WritePrefix=status)
            states, _ = update(None, self.good['required'], self.good['evidence'], checks)
            self.assertEqual(states['fileObservation'], 'supported')
            self.assertEqual(states['handoff'], status)


if __name__ == '__main__':
    unittest.main()
