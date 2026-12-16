"""Exercise the explicit EOF shape and its call sites without executing corpus code."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from bind import compare
from index import DLL

SOURCE = """
class Sample {
    const long Cap = 10L * 1024 * 1024;
    static async Task<byte[]> Read(HttpContent input, long bound) {
        await using var source = await input.ReadAsStreamAsync();
        using var dest = new MemoryStream();
        var data = new byte[16 * 1024];
        long sum = 0;
        while (true) {
            var n = await source.ReadAsync(data, 0, data.Length);
            if (n == 0) break;
            sum += n;
            if (sum > bound) throw new InvalidOperationException("excess");
            dest.Write(data, 0, n);
        }
        return dest.ToArray();
    }
    static void Invoke(HttpContent content, long userLimit) {
        Read(content, Cap);
        Read(bound: 2097152, input: content);
        Read(content, userLimit);
        Read(content, long.MaxValue);
        Read(content, missing);
#if FULL
        Read(content, 11 * 1024 * 1024);
#endif
    }
}
"""


def inspect(source):
    with tempfile.TemporaryDirectory() as tmp:
        file = Path(tmp)/'Sample.cs'
        file.write_text(source)
        return json.loads(subprocess.check_output(['dotnet', DLL, 'stream', file, 'Read']))


class BindingTests(unittest.TestCase):
    def test_shared_method_distinct_sites(self):
        result = inspect(SOURCE)
        self.assertEqual(result['status'], 'symbolic')
        calls = compare(result, dict(limit=10485760, maxChunk=8192))
        self.assertEqual([c['status'] for c in calls],
                         ['constant','constant','dynamic','outside-domain','unresolved'])
        self.assertEqual([c['rejectAbove'] for c in calls], [10485760,2097152,None,None,None])
        self.assertEqual([c['recurrence'] for c in calls],
                         ['matches','counterexample','unknown','unknown','unknown'])
        self.assertFalse(any(c['sameChunkBound'] for c in calls))
        self.assertEqual(calls[1]['witness'], dict(previous=2097152, read=1, readerAccepts=False,
                                                   recipeAccepts=True))
        reverse = compare(result, dict(limit=2097152, maxChunk=16384))
        self.assertEqual(reverse[0]['witness'], dict(previous=2097152, read=1, readerAccepts=True,
                                                     recipeAccepts=False))
        self.assertEqual(reverse[1]['recurrence'], 'matches')
        self.assertTrue(reverse[1]['sameChunkBound'])

    def test_other_configuration(self):
        result = inspect('#define FULL\n'+SOURCE.replace('data, 0, data.Length', 'data'))
        self.assertEqual(result['evidence']['sites'][-1]['rejectAbove'], 11534336)

    def test_unsupported_changes(self):
        for change in ['sum >= bound', 'sum > bound - 1']:
            self.assertEqual(inspect(SOURCE.replace('sum > bound', change))['status'], 'unknown')
        write = 'dest.Write(data, 0, n);'
        moved = SOURCE.replace(write, '').replace('sum += n;', write+' sum += n;')
        self.assertEqual(inspect(moved)['status'], 'unknown')


if __name__ == '__main__':
    unittest.main()
