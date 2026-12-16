from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import booking_list
import catalogue
import compose
import prompt
from verify_compose import REQUEST

LIST = REQUEST.replace('Check room booking conflicts',
                       'Find the first conflicting room booking pair in input order')


class ListTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'local.json'
        self.path.write_bytes(catalogue.DEFAULT.read_bytes())

    def test_planning_descends_to_missing_leaf(self):
        with patch('subprocess.run',side_effect=AssertionError('planning must be offline')):
            result,files = compose.resolve(LIST,self.path)
        self.assertIsNone(files)
        parent = result['resolution']
        self.assertEqual(parent['contract']['pair'],prompt.parse(REQUEST))
        child, = parent['children']
        self.assertEqual(child['children'][1]['route'],'needsGeneration')
        with self.assertRaises(ValueError):
            prompt.parse(LIST.replace(' in input order',''))

    def test_child_then_parent_then_offline(self):
        pair,source = compose.resolve(REQUEST,self.path,build=True)
        with patch('shifts.derive',side_effect=AssertionError('unneeded synthesis')):
            built,files = compose.resolve(LIST,self.path,build=True)
        parent = built['resolution']
        self.assertEqual(parent['children'][0]['route'],'retrieved')
        self.assertEqual(parent['childProof'],pair['resolution']['proofHash'])
        self.assertEqual(parent['evidence'],'tested')
        self.assertEqual(parent['cursorEvidence'],booking_list.cursor.load(files['Rooms.csproj'])[1])
        self.assertEqual(set(files)-set(source),{'PairCursor.cs'})
        self.assertEqual(parent['comparisons'],4692)
        self.assertEqual(parent['rejected']['adjacent']['actual'],'free')
        self.assertEqual(parent['rejected']['secondIndexFirst']['actual'],'1,2')
        self.assertEqual(parent['traversal'],'firstIndexFirst')
        self.assertEqual([k for k in source if source[k]!=files[k]],['Program.cs'])
        with patch('subprocess.run',side_effect=AssertionError('offline retrieval')):
            cached,same = compose.resolve(LIST.replace('7 days','1 week'),self.path)
            self.assertEqual(cached['resolution']['route'],'retrieved')
            self.assertEqual(same,files)
        with patch.dict(booking_list.LOOPS,firstIndexFirst=booking_list.LOOPS['adjacent']):
            with self.assertRaisesRegex(ValueError,'Stale list'):
                compose.resolve(LIST,self.path)
        catalogue.save(self.path,catalogue.read(catalogue.DEFAULT))
        with self.assertRaisesRegex(ValueError,'Missing pair'):
            compose.resolve(LIST,self.path)

    def test_failed_traversal_does_not_register_parent(self):
        before = self.path.read_bytes()
        with patch.dict(booking_list.LOOPS,{'adjacent':booking_list.LOOPS['adjacent']},clear=True):
            with self.assertRaises(ValueError) as error:
                compose.resolve(LIST.replace('15 minutes','10 minutes'),self.path,build=True)
        self.assertEqual(error.exception.args[0]['adjacent']['expected'],'0,2')
        self.assertEqual(before,self.path.read_bytes())
