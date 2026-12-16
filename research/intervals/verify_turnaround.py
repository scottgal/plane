from datetime import datetime, timedelta, timezone
from itertools import combinations, product
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import rooms
from turnaround import analyse


class TurnaroundTests(unittest.TestCase):
    def test_zero_gap_reuses_unchanged_client(self):
        result, files = analyse(0)
        self.assertEqual(files, rooms.lookup(5,adapt=True)[1])
        self.assertEqual(result['replayed'],{})

    def test_one_slot_distinguishes_touching_from_a_gap(self):
        result, _ = analyse(1)
        self.assertEqual(result['checks']['RanksSuffice'],'proved')
        self.assertEqual(result['checks']['OriginalDecision'],'refuted')

    def test_two_slots_require_information_before_ranking(self):
        result, files = analyse(2)
        first, second = result['replayed']['RanksSuffice']
        def ranks(pair):
            return [sorted(pair).index(x) for x in pair]
        def separation(pair):
            s,e,t,u = pair
            return max(t-e,s-u)
        self.assertEqual(ranks(first),ranks(second))
        self.assertNotEqual(separation(first) < 2,separation(second) < 2)
        self.assertEqual(files['Calendar.cs'],rooms.load()['entry']['source'])

        self.check_client(files)

    def test_derived_client(self):
        result, files = analyse(2,derive=True)
        self.assertEqual(result['search']['outwardSlots'],[0,2,0,2])
        self.assertEqual(result['checks']['ExtendBeforeRanking'],'proved')
        self.check_client(files)

    def check_client(self,files):
        origin = datetime(2026,12,14,tzinfo=timezone.utc)
        def instant(slot):
            return (origin+timedelta(minutes=5*slot)).isoformat()
        edges = [0,1,2,3,4,2012,2013,2014,2015,2016]
        bookings = list(combinations(edges,2))
        rows, expected = [], []
        for (s,e),(t,u),room in product(bookings,bookings,(0,1)):
            rows.append(f'0,{instant(s)},{instant(e)},{room},{instant(t)},{instant(u)}')
            expected.append('clash' if room == 0 and max(t-e,s-u) < 2 else 'free')
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            rooms.write_client(files,root)
            subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                           stdout=subprocess.DEVNULL,check=True,timeout=90)
            run = subprocess.run(['dotnet','bin/Release/net10.0/Rooms.dll',origin.isoformat()],
                                 cwd=root,input='\n'.join(rows),text=True,capture_output=True,
                                 check=True,timeout=30)
            self.assertEqual(run.stdout.splitlines(),expected)

    def test_reject_incorrect_extension(self):
        original = rooms.compiled_report
        def mutate(files,prover):
            files['Turnaround.cs'] = files['Turnaround.cs'].replace('u + Gap','u')
            return original(files,prover)
        with patch('rooms.compiled_report',side_effect=mutate), self.assertRaises(ValueError) as err:
            analyse(2)
        checks = {c['method']:c['status'] for c in err.exception.args[0]['checks']}
        self.assertEqual(checks['ExtendBeforeRanking'],'refuted')

    def test_bounds(self):
        for gap in (-1,2017,False,1.5):
            with self.assertRaises(ValueError):
                analyse(gap)
