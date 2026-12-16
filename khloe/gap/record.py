"""Check the expected experiment including direct witness replay on .NET 11."""
import json
from pathlib import Path
import re
import subprocess
import sys
from generate import candidates
from lookup import inputs, digest

work, sdk, dll, core = sys.argv[1:]
folder = Path(work)
report = json.loads((folder/'report').read_text())
errors = dict(line.split() for line in (folder/'runtime').read_text().splitlines())
checks = {c['method']: c for c in report['checks']}
if report['error'] or len(report['checks']) != 4:
    raise ValueError('Unexpected proof report')
rows = []
for name, model, expr in candidates():
    check = checks[name]
    expected = 'proved' if name.startswith('Coder') else 'refuted'
    if check['status'] != expected or (int(errors[name]) == 0) != (expected == 'proved'):
        raise ValueError('Outcome changed: ' + name)
    replay = []
    if expected == 'refuted':
        values = re.findall(r'(count|length|limit) = (-?\d+)', check['message'])
        args = dict(values)
        output = subprocess.check_output([sdk, dll, name, args['count'], args['length'], args['limit']],
                                         text=True, timeout=10)
        if output.strip() != 'confirmed':
            raise ValueError('Failed direct replay')
        replay.append('confirmed by compiled .NET 11 fixture')
    rows.append(dict(method=name, model=model, expression=expr, status=check['status'],
                     message=check['message'], replays=replay, mismatches=int(errors[name])))
print(json.dumps(dict(inputs=inputs(), assemblySha256=digest(Path(dll).read_bytes()),
                      corelib=Path(core).parent.name, tool='DotNetProve 0.1.6', checks=rows), indent=2))
