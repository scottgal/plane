import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from run import FETCH, HERE, LEAVES, READER_CASES, aggregate, extract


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
