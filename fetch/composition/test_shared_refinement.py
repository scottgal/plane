import json
import unittest
from unittest.mock import patch

import induction
from induction import CommonObligations, SOURCE
from reuse import verify
from shared_proofs import compare, experiment
from shared_refinement import fixtures


class SharedRefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows,cls.methods,cls.records = fixtures()

    def test_only_relation_queries_transfer(self):
        result = experiment(self.rows,self.methods,self.records)
        self.assertEqual(result,json.loads((SOURCE/'shared-refinement-observed.json').read_text()))
        self.assertEqual(result['local']['totalQueries'],74)
        shared = result['shared']
        self.assertEqual(shared['totalQueries'],48)
        first,second,bad = shared['readers'].values()
        self.assertEqual(first['shared'],[])
        self.assertEqual(second['queries'],5)
        self.assertEqual(len(second['shared']),25)
        self.assertEqual(bad['shared'],['relation.base.premise'])
        self.assertEqual(bad['result']['failure'],'early')

    def test_bad_reader_first_does_not_poison_later_proofs(self):
        reverse = compare(dict(reversed(list(self.rows.items()))),self.methods,self.records,share=True)
        bad,first,second = reverse['readers'].values()
        self.assertEqual(bad['result']['failure'],'early')
        self.assertEqual(first['result']['status'],'proved')
        self.assertEqual(second['result']['status'],'proved')
        self.assertEqual(second['queries'],5)
        self.assertEqual(len(second['shared']),25)

    def test_fresh_preservation_checks_and_changed_model(self):
        common = CommonObligations()
        def run(name):
            return verify(self.rows[name],self.methods,'SingleCopy',[4092,4100],
                          self.records,reuse=True,common=common)
        run('remaining')
        with patch('induction.MODEL',induction.MODEL+'\n'):
            self.assertEqual(run('pendingOne')['status'],'proved')
            self.assertEqual(common.hits,[])
        with patch('induction.solve',wraps=induction.solve) as solver:
            self.assertEqual(run('pendingOne')['status'],'proved')
            self.assertEqual(solver.call_count,5)
            update = induction.transition(self.rows['pendingOne']['copySite'])
            self.assertTrue(all(update in call.args[0] for call in solver.call_args_list))

    def test_staged_answers_and_inconclusive_classification(self):
        common = CommonObligations()
        def check():
            return common.check('relation.early',None,'true')
        with patch('induction.solve',side_effect=['unknown','sat','sat']) as solver:
            with common.reader():
                self.assertEqual(check(),'unknown')
            with common.reader():
                self.assertEqual(check(),'sat')
                self.assertEqual(check(),'sat')
                self.assertEqual(common.hits,[])
            with common.reader():
                self.assertEqual(check(),'sat')
            self.assertEqual(solver.call_count,3)
            self.assertEqual(common.hits,['relation.early'])
