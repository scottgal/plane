import json
import unittest
from unittest.mock import patch

import induction
from induction import CommonObligations, SOURCE, prove_counter
from reuse import verify
from shared_proofs import compare, experiment


class SharedProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(name):
            return json.loads((SOURCE/name).read_text())
        cls.rows = load('predict-readers.json')
        cls.records = load('strategies.json')
        cls.report = load('parents-observed.json')
        cls.methods = cls.report['methods']
        cls.bounds = [4092,4100]

    def test_same_results_and_only_common_obligations_shared(self):
        result = experiment(self.rows,self.methods,self.records)
        self.assertEqual(result,json.loads((SOURCE/'shared-proofs-observed.json').read_text()))
        self.assertEqual(result['local']['totalQueries'],44)
        self.assertEqual(result['shared']['totalQueries'],38)
        reverse = compare(dict(reversed(list(self.rows.items()))),self.methods,self.records,share=True)
        self.assertEqual(reverse['totalQueries'],38)
        for batch,first,second in [(result['shared'],'accumulate','position'),
                                   (reverse,'position','accumulate')]:
            self.assertEqual(batch['readers'][first]['queries'],7)
            self.assertEqual(batch['readers'][second]['queries'],1)
            self.assertEqual(batch['readers'][second]['shared'],
                             ['base.premise','base.goal','step.premise','exit.premise',
                              'exit.goal','firstComplete.goal'])
            self.assertEqual(batch['readers']['remaining']['shared'],[])

    def test_new_update_still_has_to_prove_preservation(self):
        common = CommonObligations()
        prove_counter(self.rows['accumulate']['copySite'],self.bounds,common=common)
        bad = self.report['children']['candidates']['finalise']
        with patch('induction.solve',wraps=induction.solve) as solver:
            proof = prove_counter(bad['copySite'],self.bounds,common=common)
            self.assertEqual(solver.call_count,1)
            self.assertEqual(proof['checks']['step'],'failed')
        for name,kind in [('finalise','early'),('catchUp','late')]:
            row = self.report['children']['candidates'][name]
            result = verify(row,self.methods,'SingleCopy',self.bounds,self.records,reuse=True,common=common)
            self.assertEqual((result['status'],result['failure']),('counterexample',kind))

    def test_scope_includes_model_interval_and_consumer(self):
        common = CommonObligations()
        row = self.rows['accumulate']
        verify(row,self.methods,'SingleCopy',self.bounds,self.records,reuse=True,common=common)
        prove_counter(row['copySite'],[0,8],common=common)
        with patch('induction.MODEL',induction.MODEL+'\n'):
            prove_counter(row['copySite'],self.bounds,common=common)
        for change in [dict(row,copySite={}),dict(row,copySite=dict(row['copySite'],listingHash='old'))]:
            result = verify(change,self.methods,'SingleCopy',self.bounds,self.records,reuse=True,common=common)
            self.assertEqual(result['status'],'unknown')
        result = verify(row,self.methods,'History',self.bounds,self.records,reuse=True,common=common)
        self.assertEqual(result['status'],'unknown')
        self.assertEqual(common.hits,[])

    def test_only_expected_definitive_results_are_retained(self):
        common = CommonObligations()
        with patch('induction.solve',side_effect=['unknown','sat','unsat']) as solver:
            for expected in ('unknown','sat','unsat','unsat'):
                self.assertEqual(common.check('example','unsat','false'),expected)
            self.assertEqual(solver.call_count,3)
            self.assertEqual(common.hits,['example'])
