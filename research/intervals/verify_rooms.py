"""Check offline retrieval, evidence boundaries and the emitted timestamp caller."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import rooms as r


class RoomTests(unittest.TestCase):
    def test_lookup_without_tools(self):
        with patch('subprocess.run',side_effect=AssertionError('external process during lookup')):
            entry = r.load()['entry']
            for minutes,days in [(15,7),(1,1),(5,5),(10,10)]:
                result, files = r.lookup(minutes,days)
                self.assertEqual(result['status'],'covered')
                self.assertEqual(files['Calendar.cs'],entry['source'])
                self.assertNotIn('Records.cs',files)
                self.assertIn('packing.LICENSE',files)

    def test_outside_evidence(self):
        result, files = r.lookup(5)
        self.assertIsNone(files)
        self.assertEqual(result['status'],'outsideEvidence')
        self.assertEqual(result['slots'],2016)
        self.assertEqual(result['firstUnsupported'],[1440,1441])

    def test_invalid_request(self):
        for args in [(0,1),(7,1),(True,1),(5,-1),(5,366)]:
            with self.assertRaises(ValueError):
                r.lookup(*args)

    def test_changed_source(self):
        entry = r.load()['entry']
        files = {'Calendar.cs':entry['source']+' '}
        with self.assertRaises(ValueError):
            r.register(files,entry['proof'])
        result, files = r.lookup(15)
        files['Rooms.cs'] += ' '
        with self.assertRaises(ValueError):
            r.compare(result,files)

    def test_real_reference(self):
        result, files = r.lookup(15)
        self.assertEqual(r.compare(result,files),json.loads((r.ROOMS/'observed.json').read_text()))

    def test_standalone_and_bad_input(self):
        result, files = r.lookup(15)
        a = '7,2026-12-14T10:00:00+00:00,2026-12-14T11:00:00+00:00,'
        lines = [a+'7,2026-12-14T12:30:00+02:00,2026-12-14T13:00:00+02:00',
                 a+'7,2026-12-14T11:00:00+00:00,2026-12-14T12:00:00+00:00',
                 a+'8,2026-12-14T10:00:00+00:00,2026-12-14T11:00:00+00:00',
                 a+'7,2026-12-14T10:01:00+00:00,2026-12-14T11:00:00+00:00',
                 a+'7,2026-12-20T23:45:00+00:00,2026-12-21T00:00:00+00:00',
                 a+'7,2026-12-20T23:45:00+00:00,2026-12-21T00:15:00+00:00',
                 'invalid']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            r.write_client(files,root)
            subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                           stdout=subprocess.DEVNULL,check=True,timeout=90)
            output = subprocess.run(['dotnet','bin/Release/net10.0/Rooms.dll','2026-12-14T00:00:00+00:00'],
                                    input='\n'.join(lines)+'\n',cwd=root,text=True,
                                    capture_output=True,check=True,timeout=30)
        self.assertEqual(output.stdout.splitlines(),['clash','free','free','invalid','free','invalid','invalid'])
