import unittest
from unittest.mock import patch

import compose
import fallback
import guarded
import preference
import prompt
import rooms


def resolve(scope):
    return compose.resolve(prompt.REFERENCE_INTENT,performance_scope=scope)


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.scope = guarded.read('early-scope.json')

    def abstains(self,scope,reason):
        result,files = resolve(scope)
        node = result['resolution']
        self.assertEqual(set(node['candidates']),{'prefix9','dictionary'})
        self.assertEqual(node['preference']['reason'],reason)
        self.assertIsNone(node['preference']['preferred'])
        self.assertEqual(node['implementation'],'dictionary')
        self.assertEqual(rooms.stamp(files),node['candidates']['dictionary'])
        return result['recipeHash']

    @patch('subprocess.run',side_effect=AssertionError('Expected offline selection'))
    def test_scoped_selection_and_identity(self,_):
        result,files = resolve(self.scope)
        node = result['resolution']
        self.assertEqual(node['implementation'],'prefix9')
        self.assertEqual(node['preference']['preferred'],'prefix9')
        self.assertEqual(node['clientHash'],rooms.stamp(files))
        for key in self.scope['workload']:
            altered = guarded.read('early-scope.json')
            altered['workload'][key] = 'other'
            self.assertNotEqual(result['recipeHash'],self.abstains(altered,'workloadMismatch'))
        for key in self.scope['environment']:
            altered = guarded.read('early-scope.json')
            altered['environment'][key] = 'other'
            self.assertNotEqual(result['recipeHash'],self.abstains(altered,'environmentMismatch'))

    def test_real_inconclusive_and_vetoed_runs(self):
        for name,seed,rows in fallback.streams():
            if name in ('rare-low','frequent-high'):
                self.scope['workload'] = preference.workload(name,seed,rows)
                self.abstains(self.scope,'noiseVeto' if name=='frequent-high' else 'inconclusive')

    def test_missing_or_stale_performance_evidence(self):
        with patch('guarded.read',side_effect=FileNotFoundError()):
            self.abstains(self.scope,'missingEvidence')
        report = guarded.read('positive.json')
        report['streams']['early']['runs'][0][0]['alwaysPrefix'] = 0
        read = guarded.read
        with patch('guarded.read',side_effect=lambda name: report if name=='positive.json' else read(name)):
            self.abstains(self.scope,'invalidEvidence')

    def test_changed_request_does_not_rewrite_an_existing_recipe(self):
        result,_ = resolve(self.scope)
        self.scope['environment']['tieredCompilation'] = True
        self.assertEqual(result['recipeHash'],rooms.stamp(result['resolution']['contract']))
        self.abstains(self.scope,'environmentMismatch')

    def test_unqualified_source_blocks_emission(self):
        clients = preference.candidates()
        clients['prefix9']['Program.cs'] += '// different'
        with patch('preference.candidates',return_value=clients):
            with self.assertRaisesRegex(ValueError,'behavioural qualification'):
                resolve(self.scope)

    def test_cannot_override_budget_or_other_contracts(self):
        with self.assertRaisesRegex(ValueError,'unbudgeted'):
            compose.resolve(prompt.REFERENCE_INTENT+' for 128 references within 100 microseconds and 32768 allocated bytes',
                            performance_scope=self.scope)
        with self.assertRaisesRegex(ValueError,'unbudgeted'):
            preference.select(dict(prompt.parse(prompt.REFERENCE_INTENT),indexBase=1,performanceScope=self.scope))
        with self.assertRaisesRegex(ValueError,'performance scope'):
            resolve({})
