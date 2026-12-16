import json
import unittest
from unittest.mock import patch

import cursor
import rooms


class CursorTests(unittest.TestCase):
    def setUp(self):
        self.project = rooms.load()['entry']['project']
        self.files = cursor.inputs(self.project)

    def test_regenerate(self):
        proof = cursor.prove(self.files)
        self.assertEqual(proof,json.loads((rooms.ROOMS/'cursor.json').read_text()))
        self.assertEqual(proof['callbackCases'],1100)

    def test_skipping_still_makes_progress(self):
        self.files['PairCursor.cs'] = self.files['PairCursor.cs'].replace(
            '? j + 1 : i + 2', '? (n >= 6 && j + 2 < n ? j + 2 : j + 1) : i + 2')
        with self.assertRaises(ValueError) as error:
            cursor.prove(self.files)
        rows = {r['method']:r for r in error.exception.args[0]['checks']}
        self.assertEqual(rows['ProgressOrEnd']['status'],'proved')
        self.assertEqual(rows['NoSkippedPair']['status'],'refuted')
        self.assertIn('replay #1 confirmed (returned false)',rows['NoSkippedPair']['replays'])

    def test_changed_proof_inputs_rejected_offline(self):
        for key in self.files:
            with self.subTest(key=key), patch('cursor.inputs',return_value={**self.files,key:self.files[key]+' '}):
                with self.assertRaisesRegex(ValueError,'Stale cursor'):
                    cursor.load(self.project)
