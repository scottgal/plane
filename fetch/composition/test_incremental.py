from copy import deepcopy
import json
import unittest

from incremental import plan, affected
from run import HERE, GROUPS


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((HERE/'incremental.json').read_text())
        self.graph = self.report['baseline']
        self.success = dict.fromkeys(self.graph['roots'], 'proved')

    def test_publication_change(self):
        row = self.report['variants']['overwriteStage']
        self.assertEqual(row['rechecked'], {'PreservedUntilMove':['Composition::PreservedUntilMove']})
        self.assertEqual(row['invalidated'], {'content':['PreservedUntilMove'], 'fetchDecision':['content']})
        self.assertEqual(row['reused'], len(self.success)-1)

    def test_changed_callee_invalidates_transitive_consumers(self):
        changed = deepcopy(self.graph)
        changed['nodes']['Download::CanPublish']['hash'] = 'different'
        dirty = plan(self.graph, changed, self.success)
        self.assertEqual(set(dirty), {'IncompleteNeverPublishes', 'CorruptionNeverPublishes',
                                     'LengthAndLimit', 'Publication', 'CompleteRelease', 'Oversize'})
        self.assertNotIn('reader', affected(dirty, GROUPS))

    def test_missing_or_unsuccessful_proof(self):
        self.assertFalse(plan(self.graph, self.graph, self.success))
        for value in (None, 'refuted', 'skipped'):
            self.success['ReaderStep'] = value
            dirty = plan(self.graph, self.graph, self.success)
            self.assertEqual(dirty, {'ReaderStep':['no positive evidence']})
            self.assertIn('fetchDecision', affected(dirty, GROUPS))

    def test_clean_comparison(self):
        recorded = json.loads((HERE/'observed.json').read_text())['runs']
        self.assertEqual(self.report['groups'], {k:list(v) for k,v in GROUPS.items()})
        self.assertEqual(set(self.report['variants']), set(recorded)-{'original'})
        for name, row in self.report['variants'].items():
            self.assertTrue(row['matchesClean'])
            self.assertEqual(row['reused'] + len(row['rechecked']), len(self.success))
            self.assertEqual(row['refuted'], sorted(k for k,v in recorded[name]['checks'].items()
                                                   if v == 'refuted'))


if __name__ == '__main__':
    unittest.main()
