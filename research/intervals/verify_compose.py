from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import catalogue
import compose
import prompt
import rooms


REQUEST = 'Check room booking conflicts over 7 days with 15 minutes between bookings in 5-minute slots.'
EQUIVALENT = 'Detect room clashes in 5 minute slots with at least 15 minutes turnaround for 1 week'


class PromptTests(unittest.TestCase):
    def test_equivalent_contracts(self):
        recipe = prompt.parse(REQUEST)
        self.assertEqual(recipe,prompt.parse(EQUIVALENT))
        self.assertEqual(recipe['minimumGapSlots'],3)
        self.assertEqual(recipe['windowSlots'],2016)
        self.assertEqual(recipe,prompt.parse(REQUEST.replace('7 days','168 hours')))

    def test_unresolved_inputs_never_reach_catalogue(self):
        with patch('catalogue.read',side_effect=AssertionError('premature lookup')):
            for text in ('Check room booking conflicts',REQUEST+' except on weekends',
                         EQUIVALENT+' over 7 days',REQUEST.replace('15 minutes','17 minutes'),
                         REQUEST.replace('5-minute','10-minute'),REQUEST.replace('15 minutes','about an hour'),
                         REQUEST.replace('15 minutes','-15 minutes'),REQUEST.replace('room','staff')):
                with self.subTest(text=text), self.assertRaises(ValueError):
                    compose.resolve(text,build=True)


class CompositionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'local.json'
        self.path.write_bytes(catalogue.DEFAULT.read_bytes())

    def test_whole_recipe_preempts_decomposition(self):
        with patch('compose.children',side_effect=AssertionError('unexpected decomposition')):
            result,files = compose.resolve(REQUEST.replace('15 minutes','10 minutes'),self.path,build=True)
        self.assertEqual(result['resolution']['route'],'retrieved')
        self.assertIn('Turnaround.cs',files)

    def test_plan_stops_at_missing_leaf(self):
        before = self.path.read_bytes()
        with patch('subprocess.run',side_effect=AssertionError('planning must be offline')):
            result,files = compose.resolve(REQUEST,self.path)
        self.assertIsNone(files)
        self.assertEqual([c['route'] for c in result['resolution']['children']],
                         ['rankRecipe','needsGeneration'])
        self.assertEqual(before,self.path.read_bytes())

    def test_generation_then_whole_recipe_reuse(self):
        built,files = compose.resolve(REQUEST,self.path,build=True)
        node = built['resolution']
        base,leaf = node['children']
        self.assertEqual(leaf['route'],'generated')
        self.assertEqual(node['checks']['ExtendBeforeRanking'],'proved')
        self.assertEqual(files['Calendar.cs'],rooms.load()['entry']['source'])
        with patch('subprocess.run',side_effect=AssertionError('unexpected external process')):
            again,same = compose.resolve(EQUIVALENT,self.path,build=True)
        self.assertEqual(built['recipeHash'],again['recipeHash'])
        self.assertEqual(same,files)
        hit = again['resolution']
        self.assertEqual(hit['route'],'retrieved')
        self.assertEqual(hit['composition']['overlapProof'],base['adapterProof'])
        self.assertEqual(hit['composition']['adjustmentHash'],leaf['sourceHash'])
        self.assertEqual(hit['proofHash'],node['proofHash'])

    def test_wrong_generated_source_cannot_enter_catalogue(self):
        before = self.path.read_bytes()
        with patch('shifts.render',return_value=compose.shifts.render([0,3,0,0])):
            with self.assertRaises(ValueError) as error:
                compose.resolve(REQUEST,self.path,build=True)
        statuses = {row['method']:row['status'] for row in error.exception.args[0]['checks']}
        self.assertEqual(statuses['ExtendBeforeRanking'],'refuted')
        self.assertEqual(before,self.path.read_bytes())
