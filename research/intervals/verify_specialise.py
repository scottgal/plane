"""Run with dotnet-prove 0.1.6 on PATH."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import specialise as s


class SpecialisationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        target = Path(cls.tmp.name)/'client'
        cls.observed = s.build('dotnet-prove',target)
        cls.files = {p.name:p.read_text() for p in target.iterdir()}
        prior = json.loads((s.TEMPLATES/'derived.json').read_text())['checked']
        entry, = [r['entry'] for p in (s.HERE/'generated').glob('*.json')
                  if (r:=json.loads(p.read_text()))['digest']==prior['parent']]
        cls.base = s.client(entry['source'],prior['request'])
        cls.request = prior['request']

    def test_output(self):
        self.assertNotIn('Records.cs',self.files)
        self.assertNotIn('PlacedBox',self.files['Calendar.cs'])
        self.assertIn('packing.LICENSE',self.files)
        self.assertEqual(s.stamp(self.files),self.observed['clientHash'])
        self.assertEqual(self.observed['il']['SameTechnicianAndSharedMinute'],'proved')
        self.assertEqual(self.observed['compiledCases'],11672)
        self.assertEqual(self.observed['expression'].count('&&'),2)

    def test_same_compiled_answers(self):
        cases = list(s.examples(s.MAX))+[(s.MAX,0,1,s.MAX-1,0,1),(s.MAX,0,1,s.MAX,0,1)]
        self.assertEqual(s.run_client(self.base,cases),s.run_client(self.files,cases))

    def test_mutation_replayed(self):
        changed = dict(self.files)
        changed['Calendar.cs'] = changed['Calendar.cs'].replace('startA < ', 'startA <= ')
        self.assertNotEqual(changed,self.files)
        with self.assertRaises(ValueError) as error:
            s.measure(self.base,changed,'dotnet-prove')
        check, = error.exception.args[0]['checks']
        self.assertEqual(check['status'],'refuted')
        self.assertIn('replay #1 confirmed (returned false)',check['replays'])

    def test_unknown_does_not_accept(self):
        with patch('specialise.distinguish',return_value=('unknown',None)):
            with self.assertRaisesRegex(ValueError,'Unresolved'):
                s.minimise('true',self.request)

    def test_grammar_can_fail(self):
        with patch('specialise.atoms',return_value=[('a == b','(= ay by)')]):
            with self.assertRaisesRegex(ValueError,'No equivalent'):
                s.minimise('false',self.request)
