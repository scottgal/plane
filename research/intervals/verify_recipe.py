"""Regenerate the test evidence and check the offline recipe search."""
import json
import unittest
from unittest.mock import patch

from test_recipe import HERE, collect, index_test, matches


class RecipeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recipe = collect()
        cls.index = index_test(cls.recipe)

    def test_reproduce(self):
        self.assertEqual(dict(recipe=self.recipe, index=self.index),
                         json.loads((HERE/'recipe.json').read_text()))

    def test_count_is_a_joint_constraint(self):
        self.assertEqual(self.recipe['observed'], '1001')
        self.assertEqual(self.recipe['accepted'],
                         [format(n, '04b') for n in range(16) if bin(n).count('1') == 2])
        for col in zip(*self.recipe['accepted']):
            self.assertEqual(set(col), {'0','1'})

    def test_search_uses_test_order_and_no_solver(self):
        report = dict(self.index, questions=list(reversed(self.index['questions'])))
        with patch('discover.solve', side_effect=AssertionError('solver at lookup')):
            self.assertEqual(matches(self.recipe,report),
                             ['strict','noSeparation','otherAxis','inverted'])
            self.assertEqual(matches(self.recipe,report,True),
                             ['strict','noSeparation','otherAxis'])
            exact = dict(self.recipe,accepted=['0110'])
            self.assertEqual(matches(exact,report),['inverted'])

    def test_shared_rule_can_validate_bad_layout(self):
        runs = self.recipe['runs']
        self.assertEqual(runs['inverted'],dict(bits='0110',outcome='passed',samePosition=True))
        self.assertFalse(runs['strict']['samePosition'])
        self.assertEqual(runs['narrowAddition']['outcome'],'passed')
        self.assertEqual(self.index['unsupported'],['narrowAddition'])
        self.assertNotIn('narrowAddition',matches(self.recipe,self.index))

    def test_missing_independent_evidence(self):
        recipe = dict(self.recipe,runs={})
        self.assertEqual(matches(recipe,self.index,True),[])


if __name__ == '__main__':
    unittest.main()
