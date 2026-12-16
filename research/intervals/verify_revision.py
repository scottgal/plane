"""Change a predicate that used to be equivalent to the original."""
from itertools import product
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import discover as d
from verify_incremental import measure


class RevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = json.loads(Path(__file__).with_name('extended.json').read_text())
        cls.warm, cls.incremental = measure(cls.before, revised=True)
        cls.cold, cls.full = measure(revised=True)

    def test_changed_predicate_escapes_all_existing_examples(self):
        self.assertEqual(self.warm, json.loads(Path(__file__).with_name('revised.json').read_text()))
        self.assertEqual(self.before['equivalent'], [['strict','noSeparation']])
        self.assertEqual(self.warm['equivalent'], [])
        self.assertEqual(self.warm['questions'][:3], self.before['questions'])
        self.assertEqual(d.transfer(self.before, '000', self.warm), '000?')
        self.assertEqual(d.search(self.warm,'000?'), ['strict','noSeparation'])
        self.assertEqual(d.search(self.warm,'0000'), ['strict'])
        self.assertEqual(d.search(self.warm,'0001'), ['noSeparation'])
        self.assertEqual(self.warm['questions'][3]['pair'], ['strict','noSeparation'])
        print('Clean', self.full, 'Selective', self.incremental)
        self.assertEqual(self.incremental['cells'], 3+5)
        self.assertEqual(self.incremental['pairs'], 1)

    def test_clean_build_loses_a_caller_input(self):
        self.assertEqual(len(self.cold['questions']), 3)
        self.assertEqual(self.cold['equivalent'], self.warm['equivalent'])
        with self.assertRaisesRegex(ValueError,'Missing previous input'):
            d.transfer(self.before, '000', self.cold)
        for bits in product('01?', repeat=3):
            answers = ''.join(bits)
            carried = d.transfer(self.cold, answers, self.warm)
            self.assertEqual(d.search(self.cold, answers), d.search(self.warm, carried))

    def test_clean_build_with_retained_inputs(self):
        required = [q['inputs'] for q in self.before['questions']]
        rebuilt = d.discover(True, revised=True, required=required)
        self.assertEqual(rebuilt['equivalent'], self.warm['equivalent'])
        self.assertEqual([q['answers'] for q in rebuilt['questions']],
                         [q['answers'] for q in self.warm['questions']])
        for bits in product('01?', repeat=4):
            answers = ''.join(bits)
            self.assertEqual(d.search(rebuilt, d.transfer(self.warm, answers, rebuilt)),
                             d.search(self.warm, answers))

    def test_removing_a_model_drops_its_proofs(self):
        digest, extracted = d.extract_models(True)
        remaining = {name:m for name,m in extracted.items() if m and name != 'noSeparation'}
        with patch('discover.solve', side_effect=AssertionError('unnecessary solver call')):
            questions, equal = d.extend(self.before, digest, remaining)
        self.assertEqual(equal, [])
        self.assertTrue(all('noSeparation' not in q['answers'] for q in questions))

    def test_unrelated_proof_survives(self):
        digest, extracted = d.extract_models(True)
        models = {name:m for name,m in extracted.items() if m}
        models['inclusive'] = models['strict']
        questions, equal = d.extend(self.before, digest, models)
        self.assertEqual(equal, self.before['equivalent'])
        self.assertTrue(all(q['answers']['inclusive'] == q['answers']['strict'] for q in questions))

    def test_restore_requires_proof_again(self):
        restored, work = measure(self.warm)
        self.assertEqual(work['pairs'], 1)
        self.assertEqual(work['cells'], 4)
        self.assertEqual(restored['equivalent'], self.before['equivalent'])
        self.assertEqual(d.search(restored, '0000'), ['strict','noSeparation'])


if __name__ == '__main__':
    unittest.main()
