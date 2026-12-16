import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import resolve as r


class ResolverTests(unittest.TestCase):
    def setUp(self):
        self.evidence = json.loads((r.HERE/'recipe.json').read_text())
        self.report = json.loads((r.HERE/'acceptance.json').read_text())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def run_query(self, rule='y-face'):
        return r.resolve(self.evidence,self.report,rule,self.folder)

    def test_generate_then_reuse(self):
        first = self.run_query()
        self.assertEqual(first['status'],'generated')
        entry = first['entry']
        self.assertEqual(entry['testsPassed'],49)
        self.assertEqual(entry['placements'],125)
        self.assertEqual(entry['parent'],'otherAxis')
        self.assertEqual(entry['attempts'],['refuted']*15+['proved'])
        with patch('subprocess.run',side_effect=AssertionError('external command on reuse')):
            self.assertEqual(self.run_query(),dict(status='reused',entry=entry))
        saved, = self.folder.glob('*.json')
        saved.write_text(saved.read_text().replace('a.Position.Y <=','a.Position.Y <'))
        with self.assertRaises(ValueError):
            self.run_query()

    def test_generate_only_for_a_gap(self):
        with patch('resolve.generate',side_effect=AssertionError('unexpected generation')):
            self.assertEqual(self.run_query('volume')['status'],'matched')
            self.assertEqual(self.run_query('contact')['status'],'conflictingRequirements')
            self.report['rules']['y-face']['checks']['strict'] = {'status':'unknown'}
            self.assertEqual(self.run_query()['status'],'unresolved')

    def test_rejection_never_persists(self):
        with patch('resolve.application',side_effect=ValueError('failed test')):
            with self.assertRaisesRegex(ValueError,'failed test'):
                self.run_query()
        self.assertEqual(list(self.folder.iterdir()),[])
