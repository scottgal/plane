"""Check the compiled pair successor independently of the callback's domain."""
import json
from pathlib import Path
import subprocess
import tempfile

import rooms

METHODS = ('Start','FirstIsLeast','StopExactlyOnMatch','ProgressOrEnd','NoSkippedPair')
EXPECTED = {key:'proved' for key in METHODS}
CASES = sum(1 << (n*(n-1)//2) for n in range(6))


def inputs(project):
    files = {'Rooms.csproj':project}
    for name in ('PairCursor','CursorProof','CursorCases'):
        key = 'Program' if name == 'CursorCases' else name
        files[key+'.cs'] = (rooms.ROOMS/(name+'.cs.txt')).read_text()
    return files


def prove(files,prover='dotnet-prove'):
    report = rooms.compiled_report(files,prover)
    checks = {row['method']:row['status'] for row in report['checks']}
    if not report['expectationsMet'] or checks != EXPECTED:
        raise ValueError(report)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        rooms.write_client(files,root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True,timeout=90)
        count = int(subprocess.check_output(['dotnet','bin/Release/net10.0/Rooms.dll'],
                                            cwd=root,text=True,timeout=30))
    if count != CASES:
        raise ValueError('Missing callback cases')
    return dict(sourceHash=rooms.stamp(files),checks=checks,callbackCases=count)


def load(project):
    files = inputs(project)
    record = json.loads((rooms.ROOMS/'cursor.json').read_text())
    if record != dict(sourceHash=rooms.stamp(files),checks=EXPECTED,callbackCases=CASES):
        raise ValueError('Stale cursor evidence')
    return files['PairCursor.cs'],rooms.stamp(record)


if __name__ == '__main__':
    print(json.dumps(prove(inputs(rooms.load()['entry']['project'])),indent=2))
