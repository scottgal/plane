import json
import unittest
from unittest.mock import patch

from contracts import SOURCE
from parents import choose_shared
from symbolic import experiment, implication, outcome


class SymbolicTests(unittest.TestCase):
    def test_agreement_with_bounded_search_and_controls(self):
        result = experiment()
        self.assertEqual(result,json.loads((SOURCE/'symbolic-observed.json').read_text()))
        bounded = json.loads((SOURCE/'implications-observed.json').read_text())
        for source,targets in result['implications'].items():
            for target,proof in targets.items():
                self.assertEqual(proof['status'],bounded['implications'][source][target]['status'])
        self.assertEqual(result['controls'],dict(rawReadSize='sat',missingFinalGuarantee='sat',
                                                 singleByteMismatch='unsat'))

    def test_two_copy_witnesses_against_independent_arithmetic(self):
        for source,target in [('firstComplete','perCopy'),('finalOutput','perCopy'),
                              ('finalOutput','firstComplete')]:
            proof = implication(source,target)
            self.assertEqual(proof['minLength'],2)
            for length in (2,8,4097,2**40):
                values = {'1':1,'0':0,'length':length,'length - 1':length-1}
                sizes = [values[x] for x in proof['copies']]
                counts = [values[x] for x in proof['counts']]
                self.assertEqual(sum(sizes),length)
                self.assertTrue(all(n > 0 for n in sizes))
                final = counts[-1] == length
                holds = dict(finalOutput=final,perCopy=counts == [sizes[0],length],
                             firstComplete=final and (counts[0] == length) == (sizes[0] == length))
                self.assertTrue(holds[source])
                self.assertFalse(holds[target])

    def test_unbounded_offsets_overshoot_and_invalid_inputs(self):
        self.assertEqual(outcome('(> start 4294967296)','(> firstEnd end)','perCopy',
                                 'firstComplete'),'sat')
        self.assertEqual(outcome('(= length 0)'),'unsat')
        self.assertEqual(implication('unknown','perCopy')['status'],'unknown')
        with patch('symbolic.solve',side_effect=['sat','sat','unknown']):
            self.assertEqual(implication('perCopy','firstComplete')['status'],'unknown')
        with patch('symbolic.solve',return_value='unsat'):
            self.assertEqual(implication('perCopy','firstComplete')['status'],'unknown')

    def test_general_rule_cannot_expand_reader_scope(self):
        report = json.loads((SOURCE/'parents-observed.json').read_text())
        recipe = report['children']['recipe']
        row = report['children']['candidates']['direct']
        del row['contracts']['firstComplete']
        row['interval'] = recipe['range'] = [0,4097]
        decision = choose_shared(report['methods'],['SingleCopy'],recipe,{'direct':row},derive=True)
        self.assertIsNone(decision['selected'])
