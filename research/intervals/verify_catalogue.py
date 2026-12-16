import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import catalogue as c
import rooms


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)/'entries.json'
        self.path.write_bytes(c.DEFAULT.read_bytes())

    @patch('subprocess.run',side_effect=AssertionError('unexpected external process'))
    def test_tightest_bound_and_repaired_source(self,_):
        audit = json.loads((rooms.ROOMS/'window.json').read_text())
        c.save(self.path,list(reversed(c.read(self.path))))
        original, first = c.resolve(2016,2016,self.path,allow_search=True)
        repaired, second = c.resolve(2016,2017,self.path,allow_search=True)
        self.assertEqual(original['proofHash'],audit['baseProof'])
        self.assertEqual(repaired['clientHash'],audit['replacement']['clientHash'])
        self.assertNotEqual(first['Turnaround.cs'],second['Turnaround.cs'])
        self.assertEqual(first['Calendar.cs'],second['Calendar.cs'])

    @patch('subprocess.run',side_effect=AssertionError('unexpected external process'))
    def test_narrow_request_keeps_own_validation(self,_):
        result, files = c.resolve(2,2017,self.path)
        self.assertEqual(result['verifiedThrough'],105120)
        self.assertIn('Slots = 2017;',files['Rooms.cs'])
        self.assertEqual(result['clientHash'],rooms.stamp(files))
        self.assertNotIn('days',result)

    @patch('subprocess.run',side_effect=AssertionError('unexpected external process'))
    def test_misses_do_not_emit(self,_):
        for gap,window in [(2016,2018),(1,2016),(3,2016)]:
            result, files = c.resolve(gap,window,self.path)
            self.assertEqual(result['status'],'outsideEvidence')
            self.assertIsNone(files)

    def test_learn_once_then_retrieve(self):
        result, files = c.resolve(3,2020,self.path,allow_search=True)
        self.assertEqual(result['route'],'derived')
        with patch('subprocess.run',side_effect=AssertionError('unexpected external process')):
            reused, smaller = c.resolve(3,2018,self.path,allow_search=True)
            self.assertEqual(reused['route'],'retrieved')
            self.assertEqual(result['proofHash'],reused['proofHash'])
            self.assertEqual(files['Turnaround.cs'],smaller['Turnaround.cs'])
            self.assertNotEqual(files['Rooms.cs'],smaller['Rooms.cs'])

    def test_changed_evidence_is_not_a_miss(self):
        for field in ('source','parent','through','checks','clientHash','proofHash'):
            entries = c.read(c.DEFAULT)
            entry = next(e for e in entries if e['gapSlots']==2)
            if field == 'through':
                entry[field] -= 1
            elif field == 'checks':
                entry[field]['ExtendBeforeRanking'] = 'unknown'
            else:
                entry[field] += ' '
            self.path.write_text(json.dumps(dict(entries=entries,digest=rooms.stamp(entries))))
            with patch('catalogue.learn',side_effect=AssertionError('unexpected search')):
                with self.assertRaisesRegex(ValueError,'Stale'):
                    c.resolve(2,2016,self.path,allow_search=True)

    def test_failed_search_leaves_catalogue_intact(self):
        before = self.path.read_bytes()
        with patch('catalogue.learn',side_effect=ValueError('unproved')):
            with self.assertRaisesRegex(ValueError,'unproved'):
                c.resolve(3,2016,self.path,allow_search=True)
        self.assertEqual(before,self.path.read_bytes())

    def test_widen_before_deriving(self):
        with patch('shifts.derive',side_effect=AssertionError('unnecessary synthesis')):
            result, files = c.resolve(2016,2018,self.path,allow_search=True)
        self.assertEqual(result['route'],'reverified')
        self.assertEqual(result['rechecks'][0]['status'],'proved')
        self.assertNotEqual(result['proofHash'],result['rechecks'][0]['previousProof'])
        self.assertEqual(result['proofHash'],result['rechecks'][0]['proofHash'])
        with patch('subprocess.run',side_effect=AssertionError('must work offline')):
            cached,again = c.resolve(2016,2018,self.path)
        self.assertEqual(cached['route'],'retrieved')
        self.assertEqual(files,again)

    def test_refuted_source_yields_repair(self):
        c.save(self.path,[e for e in c.read(self.path) if e['through']==2016])
        result, files = c.resolve(2016,2017,self.path,allow_search=True)
        self.assertEqual(result['route'],'derived')
        self.assertIn(result['rechecks'][0]['pair'],([0,1,2016,2017],[2016,2017,0,1]))
        self.assertEqual(files,c.resolve(2016,2017,c.DEFAULT)[1])

    def test_unknown_does_not_trigger_search(self):
        before = self.path.read_bytes()
        with patch('rooms.compiled_report',return_value={'checks':[]}), patch('catalogue.learn') as learn:
            with self.assertRaises(ValueError):
                c.resolve(2016,2018,self.path,allow_search=True)
            learn.assert_not_called()
        self.assertEqual(before,self.path.read_bytes())
