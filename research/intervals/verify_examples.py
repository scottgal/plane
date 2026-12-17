import unittest
from unittest.mock import patch

import cursor
import guarded
import preference
import recheck
from verify_siblings import prefix_revision


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self.base = guarded.read('jsonl-checks.json')
        self.extra = guarded.read('invoice-cases.json')
        self.extended = guarded.read('invoice-checks.json')

    def test_run_only_new_examples_and_replay_offline(self):
        actions,record,clients = recheck.evaluate('jsonl',self.base,extra=self.extra)
        self.assertEqual(set(actions.values()),{'extend'})
        self.assertIsNone(record)
        self.assertIsNone(clients)
        with patch('cursor.compare',wraps=cursor.compare) as compare:
            _,record,_ = recheck.evaluate('jsonl',self.base,extra=self.extra,run=True)
            self.assertEqual(record,self.extended)
            self.assertEqual([len(call.args[1]) for call in compare.call_args_list],[1]*6)
            for extra in (None,self.extra):
                actions,replayed,_ = recheck.evaluate('jsonl',record,extra=extra,run=True)
                self.assertEqual(set(actions.values()),{'reuse'})
                self.assertEqual(replayed,record)
            self.assertEqual(compare.call_count,6)

    def test_short_key_bug_survives_old_examples_only(self):
        clients = preference.candidates()
        for files in clients.values():
            files['Search.cs'] = files['Search.cs'].replace('values[j]', 'values[j][..Math.Min(3, values[j].Length)]')
        with patch('preference.candidates',return_value=clients):
            _,baseline,_ = recheck.evaluate('jsonl',self.base,run=True)
            with patch('cursor.compare',wraps=cursor.compare) as compare:
                with self.assertRaises(ValueError) as failure:
                    recheck.evaluate('jsonl',baseline,extra=self.extra,run=True)
                name,detail = failure.exception.args[0]
                self.assertEqual(name,'search:dictionary')
                self.assertEqual(detail['expected'],'0,20')
                self.assertEqual(detail['actual'],'0,1')
                self.assertEqual(compare.call_args.args[1],list(self.extra.items()))

    def test_changed_expected_answer_is_rechecked(self):
        wrong = dict.fromkeys(self.extra,'unique')
        with patch('cursor.compare',wraps=cursor.compare) as compare:
            with self.assertRaisesRegex(ValueError,'search:dictionary'):
                recheck.evaluate('jsonl',self.extended,extra=wrong,run=True)
            self.assertEqual(compare.call_count,1)
            self.assertEqual(compare.call_args.args[1],list(wrong.items()))

    def test_source_change_requires_whole_suite_for_that_branch(self):
        with patch('preference.candidates',return_value=prefix_revision()):
            actions,_,_ = recheck.evaluate('jsonl',self.base,extra=self.extra)
            self.assertEqual({key for key,v in actions.items() if v=='check'},{'search:prefix9','prefix9'})
            self.assertEqual(actions['dictionary'],'extend')

    def test_existing_output_needs_no_formatter_work(self):
        actions,_,_ = recheck.evaluate('jsonl',self.base,extra={'new\tother':'unique'})
        self.assertEqual(actions['format'],'reuse')
        self.assertEqual(actions['parse'],'extend')

    def test_refuse_conflicting_baseline_or_malformed_case(self):
        for extra in [{'A\ta':'0,1'},{'x\ny':'unique'},{'x':'bad'},['x']]:
            with self.assertRaises(ValueError):
                recheck.evaluate('jsonl',self.base,extra=extra)
