import unittest
from unittest.mock import patch

import cursor
import fingerprint
import guarded
import rooms


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.index = guarded.read('fingerprints.json')
        self.audit = guarded.read('fingerprint-audit.json')

    @patch('subprocess.run',side_effect=AssertionError('Expected an offline lookup'))
    def test_frozen_probes_against_audit(self,_):
        selection = fingerprint.shortlist(self.index)
        audit = self.audit
        digest = audit.pop('digest')
        self.assertEqual(digest,rooms.stamp(audit))
        self.assertEqual(selection['index'],audit['index'])
        _,probes,suite,_ = fingerprint.inputs()
        self.assertEqual(rooms.stamp(suite),audit['suiteHash'])
        self.assertEqual(len(probes),9)
        self.assertTrue(set(probes)<=set(suite))
        rejected = set(selection['rejected'])
        self.assertEqual(len(rejected),5)
        self.assertEqual(rejected-set(audit['failures']),set())
        self.assertEqual(set(audit['failures'])-rejected,{'stripZeros','skipEmpty'})

    def test_shortlist_replays_only_survivors(self):
        with patch('cursor.compare',wraps=cursor.compare) as compare:
            result = fingerprint.verify(self.index)
        self.assertEqual(compare.call_count,5)
        self.assertEqual(set(result['passed']),set(self.index['sources'])-set(self.audit['failures']))
        self.assertEqual(set(result['passed']),{'cursor','prefix1','prefix9'})
        self.assertEqual(result['failures'],{k:self.audit['failures'][k] for k in self.audit['missed']})

    def test_missing_answer_with_recomputed_digest(self):
        self.index['outputs']['cursor'].pop()
        del self.index['digest']
        self.index['digest'] = rooms.stamp(self.index)
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            fingerprint.shortlist(self.index)

    def test_changed_source_requires_fresh_observations(self):
        clients = dict(fingerprint.candidates())
        clients['cursor']['Program.cs'] += '// changed'
        with patch('fingerprint.candidates',return_value=clients.items()):
            with self.assertRaisesRegex(ValueError,'Stale'):
                fingerprint.shortlist(self.index)

    def test_answer_order_matters(self):
        _,probes,_,_ = fingerprint.inputs()
        answers = [a for _,a in probes]
        self.assertNotEqual(fingerprint.signature(probes,answers),
                            fingerprint.signature(probes,answers[::-1]))
