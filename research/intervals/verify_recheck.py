import unittest
from unittest.mock import patch

import compose
import cursor
import guarded
import prompt
import recheck
import rooms


class RecheckTests(unittest.TestCase):
    search_reuse = {'search:dictionary':'reuse','search:prefix9':'reuse'}

    def setUp(self):
        self.compact = guarded.read('compact-checks.json')
        self.jsonl = guarded.read('jsonl-checks.json')

    def test_format_change_executes_only_outstanding_checks(self):
        with patch('cursor.compare',wraps=cursor.compare) as compare:
            actions,record,_ = recheck.evaluate('jsonl',self.compact,run=True)
        self.assertEqual(actions,dict(self.search_reuse,parse='reuse',format='check',dictionary='check',prefix9='check'))
        self.assertEqual([len(call.args[1]) for call in compare.call_args_list],[194,4144,4144])
        self.assertEqual(record,self.jsonl)

    @patch('subprocess.run',side_effect=AssertionError('Offline only'))
    def test_no_emit_before_checks_and_no_work_for_repeat_request(self,_):
        _,record,files = recheck.evaluate('jsonl',self.compact)
        self.assertIsNone(record)
        self.assertIsNone(files)
        actions,record,files = recheck.evaluate('jsonl',self.jsonl,run=True)
        self.assertEqual(set(actions.values()),{'reuse'})
        self.assertEqual(record,self.jsonl)
        self.assertEqual(set(files),{'prefix9','dictionary'})

    def test_parse_test_change_invalidates_both_parents_with_unchanged_client_source(self):
        with patch('recheck.PARSER_TEST',recheck.PARSER_TEST+'\n'):
            actions,_,files = recheck.evaluate('jsonl',self.jsonl)
            self.assertEqual(actions,dict(self.search_reuse,parse='check',format='reuse',dictionary='check',prefix9='check'))
            self.assertIsNone(files)
            with self.assertRaisesRegex(ValueError,'Stale import checks'):
                compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl')

    def test_changed_glue_reuses_leaf_checks(self):
        with patch('recheck.PROGRAM',recheck.PROGRAM+'\n'):
            actions,_,_ = recheck.evaluate('compact',self.compact)
        self.assertEqual(actions,dict(self.search_reuse,parse='reuse',format='reuse',dictionary='check',prefix9='check'))

    def test_incorrect_formatter_stops_before_parent_check(self):
        with patch.dict(recheck.FORMATS,jsonl='Compact'),patch('cursor.compare',wraps=cursor.compare) as compare:
            with self.assertRaisesRegex(ValueError,'format'):
                recheck.evaluate('jsonl',self.jsonl,run=True)
            self.assertEqual(compare.call_count,1)

    def test_tampered_record_rejected(self):
        self.jsonl['checks']['parse']['comparisons'] = 0
        with self.assertRaisesRegex(ValueError,'Changed check record'):
            recheck.evaluate('jsonl',self.jsonl)

    def test_recipe_identity_and_no_inherited_timing(self):
        compact,_ = compose.resolve(prompt.REFERENCE_INTENT,output_format='compact')
        jsonl,files = compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl')
        self.assertNotEqual(compact['recipeHash'],jsonl['recipeHash'])
        node = jsonl['resolution']
        self.assertIsNone(node['preference']['preferred'])
        self.assertEqual(node['clientHash'],rooms.stamp(files))
        with self.assertRaisesRegex(ValueError,'without a timing scope'):
            compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl',
                            performance_scope=guarded.read('import-scope.json'))
