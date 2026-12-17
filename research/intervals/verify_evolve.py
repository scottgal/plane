import unittest
from unittest.mock import patch

import cursor
import evolve
import guarded
import rooms


class EvolveTests(unittest.TestCase):
    def setUp(self):
        self.old = guarded.read('fingerprints.json')
        self.audit = guarded.read('fingerprint-audit.json')

    def test_learn_from_audited_misses_only(self):
        base,probes,_ = evolve.learn(self.old,self.audit)
        self.assertEqual(base,probes[:9])
        self.assertEqual(probes[9:],[('001\t1','unique'),('A\tA\t','invalid')])

    def test_reject_wrong_witness_and_unlinked_audit(self):
        for field,value in [('case',0),('actual','unique'),('expected','invalid')]:
            audit = guarded.read('fingerprint-audit.json')
            audit['failures']['stripZeros'][field] = value
            del audit['digest']
            audit['digest'] = rooms.stamp(audit)
            with self.assertRaisesRegex(ValueError,'witness'):
                evolve.learn(self.old,audit)
        self.audit['index'] = 'wrong'
        del self.audit['digest']
        self.audit['digest'] = rooms.stamp(self.audit)
        with self.assertRaisesRegex(ValueError,'audit'):
            evolve.learn(self.old,self.audit)

    def test_source_change_discards_cached_answers(self):
        old,base,probes,_,clients,_ = evolve.inputs()
        files = dict(clients['cursor'])
        files['Program.cs'] += '// revised'
        with patch('cursor.responses',return_value=['x']*len(probes)) as run:
            answers = evolve.observe(files,probes,base,old)
            run.assert_called_once_with(files,probes)
            self.assertEqual(answers,['x']*11)
            with self.assertRaisesRegex(ValueError,'unchanged prefix'):
                evolve.observe(files,probes[::-1],base,old)

    def test_reuse_counts_and_compiled_replay(self):
        saved = guarded.read('evolved.json')
        old,base,probes,_,clients,_ = evolve.inputs()
        with patch('cursor.responses',wraps=cursor.responses) as run:
            answers = evolve.observe(clients['stripZeros'],probes,base,old)
            run.assert_called_once_with(clients['stripZeros'],probes[9:])
            self.assertEqual(answers,saved['outputs']['stripZeros'])
        def replay(files,cases):
            name = next(k for k,h in saved['sources'].items() if h==rooms.stamp(files))
            return saved['outputs'][name][-len(cases):]
        with patch('cursor.responses',side_effect=replay) as run:
            self.assertEqual(evolve.index(),saved)
            self.assertEqual([len(c.args[1]) for c in run.call_args_list],[2]*10+[11]*7)
            run.reset_mock()
            self.assertEqual(evolve.index(clean=True),saved)
            self.assertEqual([len(c.args[1]) for c in run.call_args_list],[11]*17)

    @patch('subprocess.run',side_effect=AssertionError('Offline lookup only'))
    def test_audit_and_offline_lookup(self,_):
        saved = guarded.read('evolved.json')
        result = evolve.lookup(saved)
        audit = guarded.read('evolved-audit.json')
        digest = audit.pop('digest')
        self.assertEqual(digest,rooms.stamp(audit))
        self.assertEqual(audit['index'],saved['digest'])
        self.assertEqual(audit['suiteHash'],self.audit['suiteHash'])
        self.assertEqual(audit['previous']['missed'],[])
        self.assertEqual(audit['fresh']['missed'],['dropLeading'])
        for group in ('previous','fresh'):
            self.assertEqual(audit[group]['falseRejections'],[])
        self.assertEqual(set(result['previousMatches'])-set(result['needsVerification']),
                         {'stripZeros','skipEmpty','cursorZeros','dropTrailing'})
        self.assertEqual(set(result['needsVerification'])-set(audit['failures']),
                         {'cursor','prefix1','prefix9','prefix4','prefix16'})
