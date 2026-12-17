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


def resolve(goal,project):
    if goal['order'] != 'lexicographic' or goal['indexBase'] != 0:
        raise ValueError('Cursor requires zero-based lexicographic pair order')
    return load(project)


def responses(files, examples, *args):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        rooms.write_client(files,root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True,timeout=90)
        project, = (Path(name) for name in files if name.endswith('.csproj'))
        run = subprocess.run(['dotnet','bin/Release/net10.0/'+project.stem+'.dll',*args],
                             input=''.join(line+'\n' for line,_ in examples),cwd=root,
                             text=True,capture_output=True,check=True,timeout=30)
    answers = run.stdout.splitlines()
    if len(answers) != len(examples):
        raise ValueError('Unexpected list response count')
    return answers


def compare(files, examples, *args):
    answers = responses(files,examples,*args)
    for index, ((_,expected),actual) in enumerate(zip(examples,answers)):
        if actual != expected:
            return dict(case=index,expected=expected,actual=actual)
    return None


def project():
    return (rooms.ROOMS/'Cursor.csproj.txt').read_text()


if __name__ == '__main__':
    print(json.dumps(prove(inputs(project())),indent=2))
