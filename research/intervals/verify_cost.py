import json
import unittest
from unittest.mock import patch

import compose
import cost
import cursor
import prompt
import references
import rooms


def request(us, allocated, n=1024):
    return f'{prompt.REFERENCE_INTENT} for {n} references within {us} microseconds and {allocated} allocated bytes'


class CostTests(unittest.TestCase):
    def test_cursor_and_dictionary_clients(self):
        examples = list(references.cases())
        for name in cost.NAMES:
            self.assertIsNone(cursor.compare(cost.assemble(name),examples))
        failure = cursor.compare(cost.assemble('firstRepeat'),examples)
        self.assertEqual(failure,dict(case=4,expected='0,3',actual='1,2'))

    @patch('subprocess.run',side_effect=AssertionError('offline selection only'))
    def test_budgets_change_source(self,_):
        fast,files = compose.resolve(request(100,32768))
        lean,small = compose.resolve(request(5000,128))
        self.assertEqual(fast['resolution']['implementation'],'dictionary')
        self.assertEqual(lean['resolution']['implementation'],'cursor')
        self.assertNotIn('PairCursor.cs',files)
        self.assertIn('PairCursor.cs',small)
        self.assertNotIn('cursorEvidence',fast['resolution'])
        self.assertEqual(lean['resolution']['cursorEvidence'],cursor.load(cursor.project())[1])
        self.assertEqual(fast['resolution']['measurements'],lean['resolution']['measurements'])
        self.assertNotEqual(fast['recipeHash'],lean['recipeHash'])

    def test_no_compensation_or_extrapolation(self):
        result,files = compose.resolve(request(100,128),build=True)
        self.assertIsNone(files)
        rows = result['resolution']['candidates']
        self.assertEqual(rows['cursor']['exceeded'],['time'])
        self.assertEqual(rows['dictionary']['exceeded'],['allocation'])
        result,files = compose.resolve(request(5000,32768,999))
        self.assertIsNone(files)
        self.assertEqual(result['resolution']['candidates']['cursor']['status'],'unmeasured')

    def test_reject_changed_code_and_measurements(self):
        with patch('cost.harness',return_value='changed'):
            with self.assertRaisesRegex(ValueError,'Stale performance'):
                compose.resolve(request(100,32768))
        with patch.dict(references.COMPARISONS,ordinal='true'):
            with self.assertRaisesRegex(ValueError,'Changed measured client'):
                compose.resolve(request(100,32768))
        record = json.loads(cost.RECORD.read_text())
        record['candidates']['cursor']['results'].pop()
        with patch('cost.RECORD') as receipt:
            receipt.read_text.return_value = json.dumps(record)
            with self.assertRaisesRegex(ValueError,'Stale performance'):
                compose.resolve(request(100,32768))
            del record['digest']
            record['digest'] = rooms.stamp(record)
            receipt.read_text.return_value = json.dumps(record)
            with self.assertRaisesRegex(ValueError,'Incomplete measurement'):
                compose.resolve(request(100,32768))

    def test_requires_explicit_units(self):
        for text in (request(100,128).replace('microseconds','milliseconds'),
                     request(100,128).replace('allocated bytes','bytes'),request(-1,128)):
            with self.assertRaises(ValueError):
                prompt.parse(text)
