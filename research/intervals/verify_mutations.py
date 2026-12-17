import unittest
from unittest.mock import patch

import cursor
import guarded
import mutations
import recheck
import rooms


class MutationTests(unittest.TestCase):
    def setUp(self):
        self.record = guarded.read('mutations.json')

    def test_oracle_order_and_boundaries(self):
        self.assertEqual(mutations.oracle('A\tB\tB\tA'),'0,3')
        self.assertEqual(mutations.oracle('A\tA\t'),'invalid')
        self.assertEqual(mutations.oracle(''),'unique')
        self.assertEqual(mutations.oracle(' A\tA'),'unique')
        self.assertEqual(mutations.oracle('é\te\u0301'),'unique')

    def test_selected_cases_detect_all_remaining_edits_in_compiled_clients(self):
        examples = list(mutations.checked_examples(self.record).items())
        self.assertEqual(len(examples),3)
        self.assertEqual(self.record['undistinguished'],['noPreallocation'])
        by_name = dict(mutations.variants())
        for name in ('original','noPreallocation'):
            self.assertIsNone(cursor.compare(by_name[name],examples))
        detected = set()
        for row in self.record['selected']:
            for name in row['detected']:
                detected.add(name)
                mismatch = cursor.compare(by_name[name],[(row['line'],row['expected'])])
                self.assertIsNotNone(mismatch,name)
        self.assertEqual(detected,{'key8','key16','trimStart','byteIndex'})

    def test_record_counts_and_generated_disagreements(self):
        results = self.record['variants']
        self.assertEqual(sum(r['baseline']>0 for r in results.values()),5)
        self.assertEqual(sum(r['invoice']>0 for r in results.values()),2)
        for row in self.record['selected']:
            self.assertTrue(all(results[name]['generated'] for name in row['detected']))

    def test_incremental_check_matches_saved_evidence(self):
        extra = mutations.checked_examples(self.record)
        prior = guarded.read('invoice-checks.json')
        with patch('cursor.compare',wraps=cursor.compare) as compare:
            _,record,_ = recheck.evaluate('jsonl',prior,run=True,extra=extra)
        self.assertEqual([len(call.args[1]) for call in compare.call_args_list],[3,1,3,3,3,3])
        self.assertEqual(record,guarded.read('mutation-checks.json'))
        actions,_,_ = recheck.evaluate('jsonl',record)
        self.assertEqual(set(actions.values()),{'reuse'})

    def test_reject_changed_expected_answer_even_with_new_digest(self):
        self.record['selected'][0]['expected'] = 'invalid'
        del self.record['digest']
        self.record['digest'] = rooms.stamp(self.record)
        with self.assertRaisesRegex(ValueError,'generated answer'):
            mutations.checked_examples(self.record)
