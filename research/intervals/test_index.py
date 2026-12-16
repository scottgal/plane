import json
from pathlib import Path
import unittest
from unittest.mock import patch

import index


class IndexTests(unittest.TestCase):
    def test_exhaustive_small_domain(self):
        rows = index.build()
        self.assertEqual(rows, json.loads(Path(__file__).with_name('rows.json').read_text()))
        observed = {name: {case: set() for case in index.CASES} for name in rows}
        pairs = [(x,y) for x in range(-2,3) for y in range(x+1,3)]
        for a,b in pairs:
            for c,d in pairs:
                width = min(b,d)-max(a,c)
                case = 'gap' if width < 0 else 'touch' if width == 0 else 'overlap'
                observed['strict'][case].add(a < d and c < b)
                observed['noSeparation'][case].add(not (b <= c or d <= a))
                observed['inclusive'][case].add(a <= d and c <= b)
                observed['oneSided'][case].add(a <= d and c < b)
        for name, cases in observed.items():
            for case, results in cases.items():
                self.assertEqual(rows[name][case], 'both' if len(results)==2 else results.pop())
        with patch('index.solve', side_effect=AssertionError('solver at lookup')):
            self.assertEqual(index.search(rows,False), ['strict','noSeparation'])
            self.assertEqual(index.search(rows,True), ['inclusive'])

    def test_unknown_and_impossible(self):
        with patch('index.solve',side_effect=['unknown','sat','unsat','unsat']):
            self.assertEqual(index.characterise('a','b'),'unknown')
            with self.assertRaises(ValueError):
                index.characterise('a','b')
        self.assertEqual(index.search({'x':dict(gap=False,touch='unknown',overlap=True)},False),[])
