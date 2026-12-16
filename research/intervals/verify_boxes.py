"""Run explicitly with python3 verify_boxes.py after a Release build of Plane."""
from itertools import product
import json
from pathlib import Path
import unittest

from boxes import build, extract
from replay import replay


class BoxTests(unittest.TestCase):
    def test_index(self):
        result = build()
        self.assertEqual(result, json.loads(Path(__file__).with_name('boxes.json').read_text()))
        original = json.loads(Path(__file__).with_name('rows.json').read_text())
        for name, row in original.items():
            self.assertEqual(result['rows'][name], row)
        self.assertEqual(result['allow'], ['strict', 'noSeparation'])
        self.assertEqual(result['reject'], ['inclusive'])
        self.assertEqual(set(result['rows']['narrowAddition'].values()), {'unknown'})

    def test_unsupported(self):
        for expression in ('', 'true', 'a.Position.X < Foo(b)', 'a.Position.X < b.Position.T',
                           'a.Position.X < (long)(b.Position.X + b.Size.Width)'):
            self.assertIsNone(extract(expression)['model'], expression)

    def test_compiled_predictions(self):
        cases = [(0, 0, 0, x, y, z) for x,y,z in product(range(-2,3), repeat=3)]
        cases.append((2147483647, 0, 0, 2147483647, 0, 0))
        outputs = replay([(*row[:3],1,1,1,*row[3:],1,1,1) for row in cases])
        self.assertEqual(len(outputs), len(cases))
        for (_,_,_,x,y,z), line in zip(cases[:-1], outputs[:-1]):
            overlap = x == y == z == 0
            closed = max(abs(x),abs(y),abs(z)) <= 1
            asymmetric = x in (-1,0) and y == z == 0
            self.assertEqual(list(line.values()), [overlap,overlap,closed,asymmetric,overlap])
        self.assertEqual(list(outputs[-1].values()), [True,True,True,True,False])


if __name__ == '__main__':
    unittest.main()
