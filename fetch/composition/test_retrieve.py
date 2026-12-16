import json
import unittest
from copy import deepcopy
from unittest.mock import patch

from contracts import solve
from retrieve import ALL, SOURCE, build, classify, covers, experiment, fixtures, lookup
from semantic import PAIRS, PATTERNS, render


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows,cls.methods = fixtures()
        cls.index = build(cls.rows)

    def test_every_pair_against_unconstrained_integer_implication(self):
        script = ['(set-logic QF_LIA)','(declare-const progress Int)',
                  '(declare-const count Int)','(declare-const length Int)',
                  '(define-fun covered ((p Int)) Int progress)',
                  '(define-fun start () Int 0)','(define-fun end () Int length)']
        for n in range(ALL+1):
            states = [p for i,p in enumerate(PATTERNS) if n & (1 << i)]
            relation = render(PAIRS,states,'0','count')
            script.append(f'(define-fun r{n} () Bool {relation})')
        expected = []
        for offered in range(ALL+1):
            for required in range(ALL+1):
                script.extend(['(push 1)',f'(assert (and r{offered} (not r{required})))',
                               '(check-sat)','(pop 1)'])
                # Logical implication includes the empty set. Retrieval excludes it.
                expected.append('unsat' if offered == 0 or covers(offered,required) else 'sat')
        self.assertEqual(solve('\n'.join(script)+'\n').split(),expected)
        self.assertFalse(any(covers(0,n) for n in range(ALL+1)))

    def test_reader_results_and_no_inference_from_contract_labels(self):
        self.assertEqual(experiment(self.rows,self.methods),
                         json.loads((SOURCE/'retrieval-observed.json').read_text()))
        without_labels = deepcopy(self.rows)
        for row in without_labels.values():
            del row['contracts']
        self.assertEqual(build(without_labels),self.index)

    def test_retrieval_needs_no_solver_or_reader_names(self):
        with patch('induction.solve',side_effect=AssertionError('Unexpected solver call')):
            def query(*entries):
                return lookup(self.index,self.methods,entries)
            download,decision,history = [query(e)['matches'] for e in ('Download','SingleCopy','History')]
            self.assertEqual([len(download),len(decision),len(history)],[7,6,3])
            self.assertTrue(set(history) < set(decision) < set(download))
            self.assertEqual(query('History','SingleCopy'),query('History'))
            self.assertEqual(query('EitherWay'),query('Download'))
            for unknown in [query(),query('Missing'),query('History','Unsupported')]:
                self.assertEqual(unknown,dict(status='unknown',matches=[]))
            self.assertEqual(lookup({24:['other']},self.methods,['History'])['matches'],['other'])

    def test_incomplete_or_contradictory_evidence(self):
        row = deepcopy(self.rows['direct'])
        for key in ['binary','proofs','interval','replays','copySite']:
            self.assertIsNone(classify({k:v for k,v in row.items() if k != key}))
        self.assertIsNone(classify(dict(row,interval=[0,8])))
        with patch('retrieve.close',return_value=dict(status='unknown')):
            self.assertIsNone(classify(row))
        row['replays'][-1]['steps'][0]['counter'] = 8
        self.assertIsNone(classify(row))
