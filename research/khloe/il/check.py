"""Require every expected observation, including the unsupported boundary."""
import hashlib
import json
from pathlib import Path
import sys

report = json.loads(Path(sys.argv[1]).read_text())
expected = dict(Reject='proved', WithinDomain='proved', PreservesBound='proved', Decisions='proved',
                StrictMutant='refuted', MissingInvariant='refuted', NoLeak='skipped')
rows = report['checks']
if (report['error'] or len(rows) != len(expected) or
        {row['method']:row['status'] for row in rows} != expected):
    raise SystemExit('unexpected proof outcome: ' + str([(r['method'],r['message']) for r in rows]))
for row in rows:
    if row['status'] == 'refuted' and 'replay #1 confirmed (returned false)' not in row['replays']:
        raise SystemExit('unconfirmed witness for ' + row['method'])
    if row['status'] == 'skipped' and 'Byte[][]' not in row['message']:
        raise SystemExit('unexpected skip: ' + row['message'])
print(json.dumps(dict(tool='DotNetProve 0.1.6', assemblySha256=hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest(),
                      checks=[{key:r[key] for key in ('method','width','status','message','replays')}
                              for r in rows]),indent=2))
