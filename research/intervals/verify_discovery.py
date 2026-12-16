"""Run explicitly after a Release build and with the pinned packing checkout."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from discover import discover, search, distinguish


class DiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = discover()
        cls.extended = discover(extended=True)

    def test_reproducible(self):
        for report, name in [(self.base,'questions'), (self.extended,'extended')]:
            self.assertEqual(report, json.loads(Path(__file__).with_name(name+'.json').read_text()))
            self.assertEqual(report['unsupported'], ['narrowAddition'])
            self.assertEqual(report['equivalent'], [['strict','noSeparation']])
            self.assertEqual(report['unresolved'], [])

    def test_lookup(self):
        with patch('discover.solve', side_effect=AssertionError('solver during lookup')):
            self.assertEqual(search(self.base,'00'), ['strict','noSeparation'])
            self.assertEqual(search(self.base,'01'), ['oneSided'])
            self.assertEqual(search(self.base,'11'), ['inclusive'])
            self.assertEqual(search(self.base,'10'), [])
            self.assertEqual(search(self.base,'0?'), ['strict','noSeparation','oneSided'])
            for invalid in ['0','0x','000']:
                with self.assertRaises(ValueError):
                    search(self.base, invalid)

    def test_new_candidate_requires_another_question(self):
        initial, updated = self.base['questions'], self.extended['questions']
        self.assertEqual([q['inputs'] for q in initial], [q['inputs'] for q in updated[:2]])
        self.assertEqual(search(self.extended,'00?'), ['strict','noSeparation','otherAxis'])
        self.assertEqual(search(self.extended,'000'), ['strict','noSeparation'])
        self.assertEqual(search(self.extended,'001'), ['otherAxis'])

    def test_unknown_does_not_prove_equivalence(self):
        with patch('discover.solve', return_value='unknown'):
            self.assertEqual(distinguish('true','false'), ('unknown',None))

    def test_reject_compiled_disagreement(self):
        with patch('discover.replay', return_value=[dict(strict=True)]):
            with self.assertRaisesRegex(ValueError, 'Compiled disagreement'):
                discover()


if __name__ == '__main__':
    unittest.main()
