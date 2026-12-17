import unittest
from unittest.mock import patch

import compose
import cursor
import guarded
import preference
import prompt
import recheck
import rooms


def prefix_revision():
    clients = preference.candidates()
    files = clients['prefix9']
    files['PooledGuard.cs'] = files['PooledGuard.cs'].replace(
        'string.Equals(values[0], values[k],', 'values[0].Equals(values[k],')
    return clients


class SiblingTests(unittest.TestCase):
    def setUp(self):
        self.prior = guarded.read('jsonl-checks.json')

    def test_prefix_revision_runs_only_one_branch(self):
        with patch('preference.candidates',return_value=prefix_revision()), \
                patch('cursor.compare',wraps=cursor.compare) as compare:
            actions,updated,_ = recheck.evaluate('jsonl',self.prior,run=True)
            self.assertEqual([k for k,v in actions.items() if v=='check'],['search:prefix9','prefix9'])
            self.assertEqual([len(call.args[1]) for call in compare.call_args_list],[4144,4144])
            self.assertEqual(updated['checks']['dictionary'],self.prior['checks']['dictionary'])
            self.assertNotEqual(updated['checks']['prefix9'],self.prior['checks']['prefix9'])
            _,again,_ = recheck.evaluate('jsonl',updated,run=True)
            self.assertEqual(again,updated)
            self.assertEqual(compare.call_count,2)

    @patch('subprocess.run',side_effect=AssertionError('Offline selection only'))
    def test_clean_sibling_still_emits_with_same_evidence(self,_):
        original,files = compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl')
        with patch('preference.candidates',return_value=prefix_revision()):
            _,record,available = recheck.evaluate('jsonl',self.prior)
            self.assertIsNone(record)
            self.assertEqual(available,{'dictionary':files})
            result,selected = compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl')
            self.assertEqual(selected,files)
            node = result['resolution']
            self.assertEqual(node['candidates'],{'dictionary':rooms.stamp(files)})
            self.assertEqual(node['qualification'],original['resolution']['qualification'])

    def test_shared_dictionary_revision_runs_both_branches(self):
        clients = preference.candidates()
        for files in clients.values():
            files['Search.cs'] = files['Search.cs'].replace('values.Length, StringComparer.Ordinal','StringComparer.Ordinal')
        with patch('preference.candidates',return_value=clients), \
                patch('cursor.compare',wraps=cursor.compare) as compare:
            actions,_,available = recheck.evaluate('jsonl',self.prior)
            self.assertIsNone(available)
            self.assertEqual({k for k,v in actions.items() if v=='check'},
                             {'search:prefix9','prefix9','search:dictionary','dictionary'})
            recheck.evaluate('jsonl',self.prior,run=True)
            self.assertEqual(compare.call_count,4)

    def test_bad_prefix_is_rejected_before_composition(self):
        clients = prefix_revision()
        files = clients['prefix9']
        files['PooledGuard.cs'] = files['PooledGuard.cs'].replace('return (0, k);','return (k, 0);')
        with patch('preference.candidates',return_value=clients), \
                patch('cursor.compare',wraps=cursor.compare) as compare:
            with self.assertRaisesRegex(ValueError,'search:prefix9'):
                recheck.evaluate('jsonl',self.prior,run=True)
            self.assertEqual(compare.call_count,1)

    def test_missing_leaf_blocks_only_its_parent(self):
        del self.prior['checks']['search:dictionary']
        del self.prior['digest']
        self.prior['digest'] = rooms.stamp(self.prior)
        with patch('guarded.read',return_value=self.prior):
            result,files = compose.resolve(prompt.REFERENCE_INTENT,output_format='jsonl')
        self.assertEqual(result['resolution']['implementation'],'prefix9')
        self.assertIn('PooledGuard.cs',files)
