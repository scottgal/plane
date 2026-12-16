import json
import unittest
from unittest.mock import patch

from contracts import SOURCE, check, select_contract, EXPECTED, OBLIGATIONS


class ContractTests(unittest.TestCase):
    def setUp(self):
        report = json.loads((SOURCE/'contracts-observed.json').read_text())
        self.recipe = json.loads((SOURCE/'contracts.json').read_text())
        self.assertEqual(report['recipe'],self.recipe)
        self.rows = report['candidates']
        self.selected = report['selected']

    def test_same_evidence_different_decisions(self):
        self.assertEqual(self.selected,{'finalOutput':'finalise','firstComplete':'completionOnly','perCopy':'direct'})
        for contract, selected in self.selected.items():
            self.assertEqual(select_contract(self.recipe,self.rows,contract),selected)
            for name,row in self.rows.items():
                self.assertEqual(row['outcomes'],EXPECTED)
                self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
                actual = check(row['copySite'],self.recipe['range'],contract)
                expected = contract in {
                    'direct': self.recipe['contracts'],
                    'completionOnly': ['finalOutput','firstComplete'],
                    'finalise': ['finalOutput'],
                    'catchUp': [],
                }[name]
                self.assertEqual(actual['status'],'proved' if expected else 'counterexample')
                self.assertEqual(select_contract(self.recipe,{name:row},contract), name if expected else None)

    def test_replays(self):
        for name,row in self.rows.items():
            for contract,result in row['contracts'].items():
                if result['status'] != 'counterexample':
                    continue
                trial, = [r for r in row['replays'] if r['plan']==result['plan']]
                if contract == 'finalOutput':
                    self.assertEqual(trial['plan'],[6,4094])
                    self.assertIsNone(trial['actual'])
                    self.assertEqual(trial['steps'][-1]['counter'],7)
                    self.assertEqual(trial['steps'][-1]['staged'],trial['expected'])
                else:
                    self.assertTrue(any(s['counter'] != sum(t['length'] for t in trial['steps'][:i+1])
                                        for i,s in enumerate(trial['steps'])))
        for trial in self.rows['finalise']['replays']:
            self.assertEqual(trial['actual'],trial['expected'])
        early, = [r for r in self.rows['finalise']['replays'] if r['plan'][0]==4094]
        self.assertEqual([s['length'] for s in early['steps']],[2,6])
        self.assertEqual([s['counter'] for s in early['steps']],[8,8])

    def test_first_completion_requires_both_directions_and_delivery(self):
        for name in ['catchUp','finalise']:
            row = self.rows[name]
            plan = row['contracts']['firstComplete']['plan']
            trial, = [r for r in row['replays'] if r['plan'] == plan]
            first = trial['steps'][0]
            self.assertNotEqual(first['length'] == 8, first['counter'] == 8)
            self.assertEqual(first['length'] == 8, name == 'catchUp')
        for trial in self.rows['completionOnly']['replays']:
            self.assertEqual(trial['actual'],trial['expected'])
            first = trial['steps'][0]
            self.assertEqual(first['length'] == 8,first['counter'] == 8)
        # A matching first comparison alone cannot excuse a bad final count.
        with patch('contracts.transition',return_value='(ite (= first 4092) (- last first) copied)'):
            failure = check({},self.recipe['range'],'firstComplete')
            self.assertEqual(failure['status'],'counterexample')
            self.assertGreaterEqual(len(failure['plan']),2)

    def test_unsupported_and_stale_evidence(self):
        self.assertIsNone(select_contract(self.recipe,self.rows,'unspecified'))
        final = self.rows['finalise']
        final['contracts']['perCopy'] = final['contracts']['finalOutput']
        self.assertIsNone(select_contract(self.recipe,{'finalise':final},'perCopy'))
        with patch('contracts.subprocess.check_output', return_value='unknown'):
            self.assertIsNone(select_contract(self.recipe,self.rows,'finalOutput'))
        for bounds in ([4092,4101],[4093,4101]):
            self.assertEqual(check(final['copySite'],bounds,'finalOutput'),{'status':'unknown'})
        del final['proofs']['Release']
        self.assertIsNone(select_contract(self.recipe,{'finalise':final},'finalOutput'))

    def test_copy_requirements_still_apply(self):
        previous = json.loads((SOURCE/'crossing-observed.json').read_text())
        for name in ('shiftSource','shortCopy','badBranch'):
            self.assertEqual(check(previous[name]['copySite'],self.recipe['range'],'finalOutput'),
                             {'status':'unknown'})
