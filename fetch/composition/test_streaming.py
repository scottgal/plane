import json
import unittest

from streaming import SOURCE, EXPECTED, OBLIGATIONS, select


class StreamingTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((SOURCE/'observed.json').read_text())
        self.rows = self.report['candidates']
        self.recipe = json.loads((SOURCE/'recipe.json').read_text())

    def test_resource_selection(self):
        self.assertEqual(self.report['payloadBytes'], 10 * 1024 * 1024)
        self.assertEqual(self.recipe,self.report['recipe'])
        self.assertEqual(select(self.recipe,self.rows),'Streamed')
        wide = max(self.rows['Whole']['allocatedBytes'])
        narrow = max(self.rows['Streamed']['allocatedBytes'])
        self.assertGreaterEqual(wide, self.report['payloadBytes'])
        self.assertEqual(select(dict(self.recipe,maxAllocatedBytes=wide),self.rows),'Whole')
        self.assertIsNone(select(dict(self.recipe,maxAllocatedBytes=narrow-1),self.rows))

    def test_managed_and_native_results(self):
        for row in [*self.rows.values(),self.report['native']]:
            self.assertEqual(row['outcomes'],EXPECTED)
            self.assertEqual(row['outcomes']['lastByteChanged'],'rejected')
            self.assertEqual(row['outcomes']['interrupted'],'rejected')
            self.assertEqual(row['outcomes']['split-1'],'correct')
        self.assertLessEqual(max(self.report['native']['allocatedBytes']),self.recipe['maxAllocatedBytes'])
        replay = self.report['integration']
        self.assertEqual(replay['consumed'],replay['requested'])
        self.assertNotEqual(replay['pathAfter'],replay['published'])

    def test_incomplete_evidence(self):
        row = self.rows['Streamed']
        self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
        for field,key in [('proofs','Intersection'),('outcomes','lastByteChanged'),('allocatedBytes',0)]:
            original = row[field].copy()
            del row[field][key]
            self.assertIsNone(select(self.recipe,self.rows))
            row[field] = original

    def test_absent_outcomes(self):
        del self.rows['Streamed']['outcomes']
        self.assertIsNone(select(self.recipe, self.rows))
