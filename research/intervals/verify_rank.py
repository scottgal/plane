"""Check the rank adapter, including independent compiled refutation and timestamp replay."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import rooms as r


class RankTests(unittest.TestCase):
    def test_proof(self):
        proof = r.prove_rank(r.proof_files(r.load()['entry']))
        self.assertEqual(proof,json.loads((r.ROOMS/'rank-proof.json').read_text()))

    def test_bad_tie_rule(self):
        files = r.proof_files(r.load()['entry'])
        files['Rank.cs'] = files['Rank.cs'].replace('otherStart < end','otherStart <= end')
        with self.assertRaises(ValueError) as failure:
            r.prove_rank(files)
        checks = {row['method']:row for row in failure.exception.args[0]['checks']}
        self.assertEqual(checks['WithinBounds']['status'],'proved')
        self.assertEqual(checks['SameDecision']['status'],'refuted')
        self.assertIn('replay #1 confirmed (returned false)',checks['SameDecision']['replays'])

    def test_offline_fallback_preserves_scalar(self):
        with patch('subprocess.run',side_effect=AssertionError('external tool on lookup')):
            self.assertEqual(r.lookup(15), r.lookup(15,adapt=True))
            self.assertEqual(r.lookup(5)[0]['status'],'outsideEvidence')
            meta, files = r.lookup(5,adapt=True)
            self.assertEqual(meta['mappedMaxEnd'],3)
            self.assertEqual(files['Calendar.cs'],r.load()['entry']['source'])
            self.assertEqual(r.lookup(1,365,True)[0]['slots'],525600)

    def test_stale_proof_cannot_authorise_emission(self):
        files = r.proof_files(r.load()['entry'])
        files['Rank.cs'] += ' '
        with patch('rooms.proof_files',return_value=files):
            with self.assertRaisesRegex(ValueError,'stale'):
                r.lookup(5,adapt=True)

    def test_compiled_reference(self):
        result = r.compare(*r.lookup(5,adapt=True))
        self.assertEqual(result,json.loads((r.ROOMS/'ranked.json').read_text()))

    def test_endpoints_beyond_previous_bound(self):
        _, files = r.lookup(5,adapt=True)
        first = '7,2026-12-20T23:40:00+00:00,2026-12-20T23:55:00+00:00,'
        rows = [first+'7,2026-12-20T23:55:00+00:00,2026-12-21T00:00:00+00:00',
                first+'7,2026-12-20T23:50:00+00:00,2026-12-21T00:00:00+00:00',
                first+'8,2026-12-20T23:50:00+00:00,2026-12-21T00:00:00+00:00',
                first+'7,2026-12-20T23:50:00+00:00,2026-12-21T00:05:00+00:00',
                first+'7,2026-12-20T23:51:00+00:00,2026-12-21T00:00:00+00:00',
                first+first[:-1],
                first+'7,2026-12-14T00:00:00+00:00,2026-12-21T00:00:00+00:00',
                first+'7,2026-12-14T00:00:00+00:00,2026-12-14T00:05:00+00:00']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            r.write_client(files,root)
            subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                           stdout=subprocess.DEVNULL,check=True,timeout=90)
            output = subprocess.run(['dotnet','bin/Release/net10.0/Rooms.dll','2026-12-14T00:00:00+00:00'],
                                    input='\n'.join(rows)+'\n',cwd=root,text=True,
                                    capture_output=True,check=True,timeout=30)
        self.assertEqual(output.stdout.splitlines(),['free','clash','free','invalid','invalid','clash','clash','free'])
