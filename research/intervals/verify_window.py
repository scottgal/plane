import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import rooms
import shifts
import turnaround
import window


class WindowTests(unittest.TestCase):
    def test_minimum_change(self):
        audit = window.audit(2016)
        recorded = json.loads((rooms.ROOMS/'window.json').read_text())
        # The two argument orders are equally good compiled witnesses.
        witness = audit['firstFailure']['replayed']
        self.assertIn(witness,([0,1,2016,2017],[2016,2017,0,1]))
        recorded['firstFailure']['replayed'] = witness
        self.assertEqual(audit,recorded)
        self.assertEqual(audit['verifiedThrough']['window'],2016)
        self.assertEqual(audit['firstFailure']['window'],2017)
        self.assertEqual(audit['replacement']['offsets'],[0,2016,0,2016])

    def test_short_gap_survives_full_year(self):
        audit = window.audit(2)
        self.assertIsNone(audit['firstFailure'])
        self.assertEqual(audit['verifiedThrough']['window'],105120)
        self.assertEqual(audit['verifiedThrough']['status'],'proved')
        self.assertNotEqual(audit['baseProof'],audit['verifiedThrough']['proofHash'])

    def test_limit(self):
        self.assertIsNone(shifts.counterexample((0,2015,0,2015),2016,2016,earliest=True))
        for invalid in (2015,105121,2017.5,True):
            with self.assertRaises(ValueError):
                window.audit(2,invalid)

    def test_timestamp_replay(self):
        result, files = turnaround.analyse(2016,derive=True,window=2017)
        self.assertNotIn('days',result)
        self.assertEqual(result['slots'],2017)
        first = '7,2026-12-14T00:00:00+00:00,2026-12-14T00:05:00+00:00'
        second = '7,2026-12-21T00:00:00+00:00,2026-12-21T00:05:00+00:00'
        rows = [first+','+second,second+','+first,first+',8'+second[1:],
                first+','+second.replace('00:05:00','00:10:00')]
        def replay(source):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                rooms.write_client(source,root)
                subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                               stdout=subprocess.DEVNULL,check=True,timeout=90)
                run = subprocess.run(['dotnet','bin/Release/net10.0/Rooms.dll','2026-12-14T00:00:00+00:00'],
                                     cwd=root,input='\n'.join(rows),text=True,capture_output=True,
                                     check=True,timeout=30)
                return run.stdout.splitlines()
        stale = dict(files)
        stale['Turnaround.cs'] = shifts.render(shifts.derive(2016)['outwardSlots'])
        self.assertEqual(replay(stale),['free','free','free','invalid'])
        self.assertEqual(replay(files),['clash','clash','free','invalid'])
