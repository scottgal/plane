import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from run import DATA_CASES, FETCH, FLOW_CASES, HERE, LEAVES, READER_CASES, aggregate, extract


class CompositionTests(unittest.TestCase):
    def setUp(self):
        self.runs = json.loads((HERE/'observed.json').read_text())['runs']

    def test_component_proofs_do_not_establish_composition(self):
        for name, record in self.runs.items():
            checks = record['checks']
            self.assertTrue(all(checks[k] == 'proved' for k in LEAVES))
            self.assertEqual(checks['FromContracts'], 'proved')
            self.assertEqual(aggregate(checks), record['groups'])
            self.assertEqual(record['groups']['fetchDecision'],
                             'proved' if name == 'original' else 'refuted')

    def test_reader_mutations_preserve_the_caller(self):
        for name in READER_CASES:
            record = self.runs[name]
            self.assertEqual(record['groups']['release'], 'proved')
            self.assertEqual(record['groups']['reader'], 'refuted')
        self.assertTrue(self.runs['falseSuccess']['stage']['rejectedComplete'])
        self.assertFalse(self.runs['falseFailure']['stage']['eofComplete'])
        self.assertEqual(self.runs['resetCounter']['stage']['update'], 'replace')

    def test_renamed_locals_and_changed_width(self):
        text = (FETCH/'Download.g.cs').read_text()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Reader.cs'
            path.write_text(text.replace('count','total').replace('size','readBytes')
                            .replace('source','input').replace('8192','4096'))
            result = extract(path)
            self.assertEqual(result['capacity'], 4096)
            self.assertEqual(result['update'], 'accumulate')
            self.assertTrue(result['eofComplete'])
            self.assertFalse(result['rejectedComplete'])

    def test_unsupported_reader_stays_unknown(self):
        text = (FETCH/'Download.g.cs').read_text()
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Reader.cs'
            for old, new in [('count += size;', 'count += size * 2;'),
                             ('if (Reject(count, size))', 'if (Reject(size, count))'),
                             ('temporary.WriteAsync', 'source.WriteAsync'),
                             ('var count = 0;', 'var count = 1;')]:
                path.write_text(text.replace(old, new))
                self.assertEqual(extract(path)['status'], 'unknown', old)

    def test_correct_decision_can_be_bypassed(self):
        for name in FLOW_CASES:
            run = self.runs[name]
            self.assertEqual(run['groups']['decision'], 'proved')
            self.assertEqual(run['checks']['DeniedPreserves'], 'refuted')
            self.assertTrue(run['flow']['denied'])
        self.assertFalse(self.runs['invertDecision']['flow']['accepted'])
        original = self.runs['original']['loopback']
        early = self.runs['moveFirst']['loopback']
        self.assertEqual([r['status'] for r in original], [r['status'] for r in early])
        self.assertEqual([r['replaced'] for r in original], [True, False, False])
        self.assertTrue(all(r['replaced'] for r in early))

    def test_original_and_unsupported_caller_shapes(self):
        source = FETCH/'Program.cs'
        flow = extract(source, 'flow')
        self.assertEqual((flow['denied'], flow['accepted']), (False, True))
        move = 'File.Move(stage, target, overwrite: true);'
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Program.cs'
            for changed in ['', move + move, 'if (length >= 0) ' + move]:
                path.write_text(source.read_text().replace(move, changed))
                self.assertEqual(extract(path, 'flow')['status'], 'unknown')

    def test_content_failures_preserve_control(self):
        for name, (_, expected, _) in DATA_CASES.items():
            run = self.runs[name]
            self.assertEqual(run['groups']['control'], 'proved')
            self.assertEqual(run['groups']['content'], 'refuted')
            self.assertEqual({k for k,v in run['checks'].items() if v == 'refuted'}, expected)
            self.assertFalse(run['loopback'][0]['digestMatchesTarget'])

    def test_pinned_file(self):
        original = self.runs['original']['pinned']
        self.assertEqual(original['reportedDigest'], original['sourceDigest'])
        self.assertEqual(original['targetDigest'], original['sourceDigest'])
        self.assertGreater(original['targetBytes'], 2 * self.runs['original']['stage']['capacity'])
        for name in ('overwriteStage', 'emptyWrite'):
            pin = self.runs[name]['pinned']
            self.assertEqual(pin['status'], 'published')
            self.assertEqual(pin['reportedDigest'], original['reportedDigest'])
            self.assertNotEqual(pin['targetDigest'], pin['reportedDigest'])
        self.assertEqual(self.runs['overwriteStage']['pinned']['targetBytes'], original['targetBytes'])
        self.assertEqual(self.runs['emptyWrite']['pinned']['targetBytes'], 0)
        self.assertEqual(self.runs['emptyHash']['pinned']['status'], 'digest-mismatch')

    def test_unmodelled_staging_effects(self):
        source = (FETCH/'Program.cs').read_text()
        move = 'File.Move(stage, target, overwrite: true);'
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'Program.cs'
            for changed in [source.replace(move, 'File.AppendAllText(stage, "x"); ' + move),
                            source.replace('new FileStream(stage,', 'new FileStream(meta,'),
                            source.replace('FileMode.CreateNew', 'FileMode.Append')]:
                path.write_text(changed)
                self.assertEqual(extract(path, 'flow')['status'], 'unknown')

    def test_missing_child_or_connection(self):
        checks = self.runs['original']['checks']
        for key in checks:
            incomplete = checks.copy()
            del incomplete[key]
            self.assertEqual(aggregate(incomplete)['fetchDecision'], 'unknown', key)
            incomplete[key] = 'skipped'
            self.assertEqual(aggregate(incomplete)['fetchDecision'], 'unknown', key)

    def test_counterexample_survives_missing_evidence_elsewhere(self):
        checks = self.runs['ignoreDigest']['checks']
        del checks['Step']
        self.assertEqual(aggregate(checks)['reader'], 'unknown')
        self.assertEqual(aggregate(checks)['fetchDecision'], 'refuted')


if __name__ == '__main__':
    unittest.main()
