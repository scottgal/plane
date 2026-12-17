import unittest
from unittest.mock import patch

import cursor
import evolve
import guarded
import probe_family
import recheck
import rooms


class FamilyTests(unittest.TestCase):
    def test_contract_and_verified_witness_required(self):
        index = guarded.read('evolved.json')
        audit = guarded.read('evolved-audit.json')
        matches = evolve.lookup(index)['needsVerification']
        suite = evolve.inputs()[3]
        index['contract']['invalid'] = 'skip'
        with self.assertRaisesRegex(ValueError,'counterexample'):
            probe_family.witness(index,audit,matches,suite)
        index['contract']['invalid'] = 'rejectEmptyField'
        audit['failures']['dropLeading']['case'] = 5
        del audit['digest']
        audit['digest'] = rooms.stamp(audit)
        with self.assertRaisesRegex(ValueError,'counterexample'):
            probe_family.witness(index,audit,matches,suite)

    def test_position_coverage_and_independent_audit(self):
        plan,_,suite,_,groups,_ = probe_family.inputs()
        self.assertEqual(len(groups['positions']),len(groups['renamed']))
        self.assertEqual(len(set(groups['positions'])),16)
        cases = plan['groups']['positions']
        self.assertEqual(cases,['\tB','B\t','\tB\tB','B\t\tB','B\tB\t'])
        self.assertTrue(set(cases[1:]).isdisjoint(dict(suite)))
        self.assertIn(('X\t\tX','invalid'),suite)
        self.assertIn((' ','unique'),suite)
        self.assertIn(('','unique'),suite)
        self.assertIn(('\t','invalid'),suite)

    @patch('subprocess.run',side_effect=AssertionError('Offline comparison'))
    def test_frozen_results(self,_):
        results = probe_family.checked(guarded.read('family-results.json'))
        self.assertEqual(results['literal']['matches'],results['renamed']['matches'])
        self.assertEqual(results['positions']['missed'],['firstTwoAndLast','onlyOne','rejectSpaces'])
        self.assertEqual(set(results['literal']['matches'])-set(results['positions']['matches']),
                         {'edgesOnly','ignoreEmptyBetweenMatches'})
        for row in results.values():
            self.assertEqual(row['falseRejections'],[])

    def test_reject_partial_observations(self):
        record = guarded.read('family-results.json')
        record['outputs']['prefix2'].pop()
        del record['digest']
        record['digest'] = rooms.stamp(record)
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            probe_family.checked(record)

    def test_compiled_interior_field_counterexample(self):
        _,clients,_,_,_,_ = probe_family.inputs()
        cases = [('B\t\tB','invalid'),('X\t\tX','invalid')]
        self.assertIsNone(cursor.compare(clients['prefix2'],cases))
        self.assertEqual(cursor.responses(clients['edgesOnly'],cases),['0,2','0,2'])

    def test_recheck_reuses_existing_example_and_formatter(self):
        extra = dict.fromkeys(probe_family.freeze()[0]['groups']['positions'],'invalid')
        prior = guarded.read('mutation-checks.json')
        with patch('cursor.compare',wraps=cursor.compare) as run:
            actions,_,_ = recheck.evaluate('jsonl',prior,run=True,extra=extra)
        self.assertEqual(actions['format'],'reuse')
        self.assertEqual([len(call.args[1]) for call in run.call_args_list],[4]*5)
