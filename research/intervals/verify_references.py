from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import catalogue
import compose
import cursor
import prompt
import references
from verify_list import LIST

REQUEST = 'Find the first duplicate reference pair in input order using exact text.'


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'local.json'
        catalogue.save(self.path,[])

    def test_requires_order_and_exact_equality(self):
        for invalid in ('input order','using exact text'):
            with self.assertRaises(ValueError):
                prompt.parse(REQUEST.replace(invalid,''))
        for change in (dict(order='bySecond'),dict(indexBase=1)):
            with self.assertRaisesRegex(ValueError,'lexicographic'):
                cursor.resolve(dict(prompt.parse(REQUEST),**change),cursor.project())

    def test_reuse_without_booking_catalogue(self):
        with patch('rooms.load',side_effect=AssertionError('unexpected booking dependency')):
            plan,files = compose.resolve(REQUEST,self.path)
            self.assertIsNone(files)
            built,files = compose.resolve(REQUEST,self.path,build=True)
            parent = built['resolution']
            self.assertEqual(parent['cursorEvidence'],plan['resolution']['cursorEvidence'])
            self.assertEqual(parent['comparisons'],3913)
            self.assertEqual(parent['comparison'],'ordinal')
            self.assertEqual(set(parent['rejected']),{'ignoreCase','trim'})
            self.assertEqual(set(files),{'References.csproj','Program.cs','PairCursor.cs'})
            with patch('subprocess.run',side_effect=AssertionError('must run offline')):
                hit,same = compose.resolve(REQUEST,self.path)
            self.assertEqual(hit['resolution']['route'],'retrieved')
            self.assertEqual(files,same)
            with patch.dict(references.COMPARISONS,ordinal='true'):
                with self.assertRaisesRegex(ValueError,'Stale duplicate'):
                    compose.resolve(REQUEST,self.path)
            with patch('cursor.project',return_value=cursor.project()+' '):
                with self.assertRaisesRegex(ValueError,'Stale cursor'):
                    compose.resolve(REQUEST,self.path)

        catalogue.save(self.path,catalogue.read(catalogue.DEFAULT))
        bookings,client = compose.resolve(LIST.replace('15 minutes','10 minutes'),self.path,build=True)
        self.assertEqual(parent['cursorEvidence'],bookings['resolution']['cursorEvidence'])
        self.assertEqual(files['PairCursor.cs'],client['PairCursor.cs'])
        self.assertEqual(len(catalogue.read_data(self.path)['parents']),2)
        self.assertEqual(compose.resolve(REQUEST,self.path)[1],files)

    def test_no_acceptable_predicate(self):
        before = self.path.read_bytes()
        with patch.dict(references.COMPARISONS,{'bad':'left.Trim() == right.Trim()'},clear=True):
            with self.assertRaises(ValueError) as err:
                compose.resolve(REQUEST,self.path,build=True)
        self.assertEqual(err.exception.args[0]['bad']['actual'],'0,1')
        self.assertEqual(self.path.read_bytes(),before)
