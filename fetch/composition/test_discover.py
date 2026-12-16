import json
import unittest
from unittest.mock import patch

from discover import SOURCE, discover, experiment


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((SOURCE/'parents-observed.json').read_text())
        cls.rows = cls.report['children']['candidates']
        cls.result = experiment(cls.report)

    def test_matches_independent_bounded_contract_checks(self):
        self.assertEqual(self.result,json.loads((SOURCE/'discovery-observed.json').read_text()))
        for name,row in self.rows.items():
            proof = self.result['readers'][name]
            self.assertEqual(len(proof['heldOut']),2)
            expected = {k for k,v in row['contracts'].items() if v['status'] == 'proved'}
            self.assertEqual(set(proof['guarantees']),expected)
        parents = self.result['parents']
        self.assertEqual(parents['SingleCopy']['compatible'],['completionOnly','direct'])
        self.assertEqual(parents['History']['compatible'],['direct'])
        self.assertEqual(parents['Unsupported']['compatible'],[])

    def test_identical_observations_diverge_and_closure_iterates(self):
        readers = self.result['readers']
        for name in ('catchUp','finalise','direct'):
            self.assertEqual(readers[name]['seed'],['complete','partialExact'])
        self.assertEqual(readers['direct']['added'],[])
        self.assertEqual(readers['finalise']['added'],[['early']])
        self.assertEqual(readers['catchUp']['added'],[['late','partialInexact'],['early']])

    def test_full_copy_alone_still_discovers_partial_inaccuracy(self):
        for name,row in self.rows.items():
            sample, = [r for r in row['replays'] if r['plan'] == [6,4094]]
            result = discover(row['copySite'],[4092,4100],sample)
            self.assertEqual(result['states'],self.result['readers'][name]['states'])
            if name == 'completionOnly':
                self.assertEqual(result['added'],[['partialInexact']])
                self.assertEqual(result['guarantees'],['finalOutput','firstComplete'])

    def test_declines_unrecognised_evidence_and_inconclusive_solver(self):
        row = self.rows['direct']
        sample = row['replays'][0]
        for site,bounds in [({},[4092,4100]),(row['copySite'],[0,8])]:
            self.assertEqual(discover(site,bounds,sample),dict(status='unknown'))
        for response in ('unknown','unsat'):
            with patch('discover.ask',return_value=response):
                self.assertEqual(discover(row['copySite'],[4092,4100],sample),dict(status='unknown'))
