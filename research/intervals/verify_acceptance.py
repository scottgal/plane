"""Compare explicit rules with the test, compiled candidates and saved follow-up."""
from copy import deepcopy
from itertools import product
import json
import subprocess
import unittest
from unittest.mock import patch

import acceptance as a
from boxes import extract
from followup import choose


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.evidence = json.loads((a.HERE/'recipe.json').read_text())
        cls.report = a.build(cls.evidence)

    def test_reproduces_and_replays(self):
        self.assertEqual(self.report,json.loads((a.HERE/'acceptance.json').read_text()))
        failed = [row for entry in self.report['rules'].values()
                  for row in entry['checks'].values() if row['status']=='refuted']
        self.assertEqual(len(failed),7)
        for row in failed:
            self.assertNotEqual(row['compiled'],row['expected'])

    def test_offline_results(self):
        with patch('subprocess.run',side_effect=AssertionError('lookup ran an external command')):
            results = {r:a.lookup(self.evidence,self.report,r) for r in a.RULES}
        self.assertEqual(results['volume'],dict(status='matched',matches=['strict','noSeparation'],requiredBits='1001'))
        self.assertEqual(results['contact'],dict(status='conflictingRequirements',matches=[],requiredBits='1111'))
        self.assertEqual(results['y-face'],dict(status='noMatch',matches=[],requiredBits='1001'))

    def test_single_followup_winner_fails_on_reversal(self):
        catalogue = json.loads((a.HERE/'extended.json').read_text())
        q = choose(self.evidence,catalogue)
        self.assertEqual(q['collision'],['otherAxis'])
        offered = a.identity(q['inputs'])
        self.assertTrue(a.expected('y-face',offered))
        counter = self.report['rules']['y-face']['checks']['otherAxis']
        self.assertEqual(a.identity(counter['inputs']),offered[6:]+offered[:6])
        self.assertTrue(counter['expected'])
        self.assertFalse(counter['compiled'])

    def test_positive_control_outside_catalogue(self):
        code = extract()['original']
        both = code.replace('Position.Y < ', 'Position.Y <= ')
        self.assertEqual(both.count(' <= '),2)
        self.assertEqual(a.check(extract(both)['model'],'y-face'),dict(status='proved'))

    def test_contact_types_and_symmetry(self):
        for offset in product([-2,-1,0,1,2],repeat=3):
            case = (0,0,0,1,1,1,*offset,1,1,1)
            x,y,z = offset
            self.assertEqual(a.expected('volume',case), x==y==z==0)
            self.assertEqual(a.expected('contact',case), max(map(abs,offset))<=1)
            self.assertEqual(a.expected('y-face',case), x==z==0 and abs(y)<=1)
            for rule in a.RULES:
                self.assertEqual(a.expected(rule,case),a.expected(rule,case[6:]+case[:6]))

    def test_uncertainty_is_not_a_refutation(self):
        recipe = self.evidence['recipe']
        for effect in [subprocess.TimeoutExpired('z3',15), [('unknown',None)]]:
            with patch('acceptance.distinguish',side_effect=effect):
                check = a.check('false','volume')
            self.assertEqual(check,dict(status='unknown'))
            self.assertEqual(a.outcome(recipe,{'x':check},'volume')['status'],'unresolved')
        self.assertEqual(a.outcome(recipe,{},'volume')['status'],'unresolved')

    def test_reject_stale_evidence(self):
        for field in ['recipe','contract','checks']:
            report = deepcopy(self.report)
            if field=='recipe':
                report['recipeHash'] = ''
            elif field=='contract':
                report['rules']['volume']['contractHash'] = ''
            else:
                del report['rules']['volume']['checks']['strict']
            with self.assertRaises(ValueError):
                a.lookup(self.evidence,report,'volume')


if __name__ == '__main__':
    unittest.main()
