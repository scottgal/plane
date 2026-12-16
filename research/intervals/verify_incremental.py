"""Measure actual solver traffic for the same five supported predicates."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import discover as d


def measure(previous=None, revised=False):
    with patch('discover.solve', wraps=d.solve) as solver, \
         patch('discover.distinguish', wraps=d.distinguish) as pairs, \
         patch('discover.predict', wraps=d.predict) as predictions:
        report = d.discover(True, previous, revised=revised)
        return report, dict(pairs=pairs.call_count,
                            cells=sum(len(c.args[0]) for c in predictions.call_args_list),
                            processes=solver.call_count,
                            checks=sum(c.args[0].count('(check-sat)') for c in solver.call_args_list))


class IncrementalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.previous = json.loads(Path(__file__).with_name('questions.json').read_text())
        cls.full, cls.cold = measure()
        cls.updated, cls.warm = measure(cls.previous)

    def test_work(self):
        print('Full', self.cold, 'Incremental', self.warm)
        self.assertEqual(self.updated, self.full)
        self.assertEqual(self.warm['pairs'], 1)
        self.assertEqual(self.warm['cells'], 7)
        for key in self.cold:
            self.assertLess(self.warm[key], self.cold[key])

    def test_preserve_intent(self):
        self.assertEqual(d.transfer(self.previous, '00', self.updated), '00?')
        reordered = deepcopy(self.updated)
        reordered['questions'].reverse()
        for q in reordered['questions']:
            q['inputs'] = dict(reversed(list(q['inputs'].items())))
        self.assertEqual(d.transfer(self.previous, '01', reordered), '?10')
        self.assertEqual(d.search(reordered,'?10'), ['oneSided'])
        with self.assertRaises(ValueError):
            d.transfer(self.previous, '00', dict(questions=[]))

    def test_repeating_no_solver(self):
        with patch('discover.solve', side_effect=AssertionError('unnecessary solver call')):
            self.assertEqual(d.discover(True,self.updated),self.updated)

    def test_stale_basis(self):
        digest, models = d.extract_models(True)
        for key in ['sourceHash','fingerprints','questions']:
            stale = deepcopy(self.previous)
            if key == 'sourceHash':
                stale[key] = 'changed'
            elif key == 'fingerprints':
                stale[key]['strict'] = 'changed'
            else:
                del stale[key][0]['answers']['strict']
            with self.assertRaises(ValueError):
                d.extend(stale, digest, models)

    def test_replay_checks_cached_answers(self):
        bad = deepcopy(self.previous)
        bad['questions'][0]['answers']['inclusive'] = False
        with self.assertRaisesRegex(ValueError,'Compiled disagreement'):
            d.discover(True, bad)


if __name__ == '__main__':
    unittest.main()
