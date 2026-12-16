import json
import unittest

from check_repair import reviewed, space
from lookup import HERE
from repair import pairs


class RepairTests(unittest.TestCase):
    def test_matched_prompts(self):
        prompts = list(pairs())
        self.assertEqual(len(prompts), 4)
        for i in (0, 2):
            _, point, retry = prompts[i]
            _, other, guided = prompts[i+1]
            self.assertEqual(point, other)
            line = '\nFailed input: count={}, length={}, limit={}. Expected true, got false.'.format(*point)
            self.assertIn(line, guided)
            self.assertEqual(guided.replace(line, ''), retry)
            self.assertNotIn('Oracle.', guided)
        self.assertEqual(len(list(reviewed())), 4)

    def test_control(self):
        family = list(space())
        self.assertEqual(len(set(family)), 64)
        choice = json.loads((HERE/'repair-results.json').read_text())['control']
        self.assertEqual(family[int(choice['selected'][5:])], choice['expression'])
        self.assertEqual((choice['status'], choice['mismatches']), ('proved', 0))
        size = choice['initial']
        for row in choice['trace']:
            self.assertGreater(row['left'], 0)
            if row['origin'].startswith('Guard'):
                self.assertLess(row['left'], size)
            size = row['left']


if __name__ == '__main__':
    unittest.main()
