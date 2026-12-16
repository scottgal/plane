import unittest
from unittest.mock import patch

import compose
import guarded
import import_line
import preference
import prompt
import rooms


def resolve(scope):
    return compose.resolve(prompt.REFERENCE_INTENT,performance_scope=scope)


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.scope = guarded.read('import-scope.json')

    def resolve_with(self,receipt):
        read = guarded.read
        def load(name):
            if name!='import-time.json':
                return read(name)
            if receipt is None:
                raise FileNotFoundError(name)
            return receipt.copy()
        with patch('guarded.read',side_effect=load):
            return resolve(self.scope)

    @patch('subprocess.run',side_effect=AssertionError('Offline selection only'))
    def test_child_win_is_not_a_parent_win(self,_):
        search,_ = resolve(guarded.read('early-scope.json'))
        result,files = resolve(self.scope)
        node = result['resolution']
        self.assertNotEqual(result['recipeHash'],search['recipeHash'])
        self.assertEqual(search['resolution']['preference']['preferred'],'prefix9')
        self.assertEqual(node['preference']['reason'],'noiseVeto')
        self.assertIsNone(node['preference']['preferred'])
        self.assertEqual(node['children'][0]['qualification'],search['resolution']['qualification'])
        self.assertEqual(node['children'][0]['implementation'],'dictionary')
        self.assertEqual(node['clientHash'],rooms.stamp(files))
        self.assertNotIn('PooledGuard.cs',files)

    def test_missing_or_wrong_surface_does_not_borrow_child_timings(self):
        for record,reason in [(None,'missingEvidence'),(guarded.read('positive.json'),'invalidEvidence')]:
            result,_ = self.resolve_with(record)
            node = result['resolution']
            self.assertEqual(set(node['candidates']),{'prefix9','dictionary'})
            self.assertEqual(node['preference']['reason'],reason)
            self.assertIsNone(node['preference']['preferred'])

    def test_scope_and_inconclusive(self):
        _,meta = import_line.timing_inputs('unused')
        self.scope['workload'] = meta['workloads']['frequent-high']
        for reason in ('inconclusive','environmentMismatch','workloadMismatch'):
            self.assertEqual(resolve(self.scope)[0]['resolution']['preference']['reason'],reason)
            if reason=='inconclusive':
                self.scope['environment']['architecture'] = 'other'
            else:
                self.scope['workload']['size'] = 64

    def test_reject_stale_glue_and_child_source(self):
        parents = import_line.compose(preference.candidates())
        parents['prefix9']['PrefixLine.cs'] += '// changed'
        with patch('import_line.compose',return_value=parents):
            with self.assertRaisesRegex(ValueError,'composition qualification'):
                resolve(self.scope)
        clients = preference.candidates()
        clients['dictionary']['Search.cs'] += '// changed'
        with patch('preference.candidates',return_value=clients):
            with self.assertRaisesRegex(ValueError,'behavioural qualification'):
                resolve(self.scope)

    def test_synthetic_parent_win_and_relabelled_decision(self):
        record = guarded.read('import-time.json')
        trial = record['streams']['early']
        for run in trial['runs']:
            for row in run:
                row.update(prefix9=80,replica=80,dictionary=100)
        trial.update(import_line.assess(trial['runs']))
        del record['digest']
        record['digest'] = rooms.stamp(record)
        result,files = self.resolve_with(record)
        node = result['resolution']
        self.assertEqual(node['preference']['preferred'],'prefix9')
        self.assertEqual(node['children'][0]['implementation'],'prefix9')
        self.assertIn('PrefixLine.cs',files)
        trial['comparisons']['prefix9 vs dictionary']['winner'] = 'dictionary'
        del record['digest']
        record['digest'] = rooms.stamp(record)
        result,_ = self.resolve_with(record)
        self.assertEqual(result['resolution']['preference']['reason'],'invalidEvidence')
