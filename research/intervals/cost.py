"""Replay duplicate contracts before measuring and selecting an implementation."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import cursor
import rooms
import references
import prompt

HERE = Path(__file__).parent/'performance'
RECORD = HERE/'observed.json'
NAMES = ('cursor','dictionary')


def assemble(name):
    project = cursor.project()
    files = {'References.csproj':project}
    template = (rooms.ROOMS/'References.cs.txt').read_text()
    prefix,marker,tail = template.partition('var found = ')
    call,_,output = tail.partition(';')
    if not marker or not output:
        raise ValueError('Unexpected reference caller')
    files['Program.cs'] = prefix+'var found = Search.Find(values);'+output.split('static bool Equal')[0]
    if name == 'cursor':
        files['PairCursor.cs'],_ = cursor.load(project)
        equal = references.COMPARISONS['ordinal']
        files['Search.cs'] = f"""internal static class Search
{{
    internal static (int, int)? Find(string[] values) => {call};
    static bool Equal(string left, string right) => {equal};
}}
"""
    else:
        code = (HERE/'Search.cs.txt').read_text()
        if name == 'firstRepeat':
            code = code.replace('if (i == 0) return (i, j);','if (i >= 0) return (i, j);')
        elif name != 'dictionary':
            raise ValueError(name)
        files['Search.cs'] = code
    return files


def harness():
    return (HERE/'Measure.cs.txt').read_text()


def measure(files):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        rooms.write_client({**files,'Program.cs':harness()},root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True,timeout=90)
        return json.loads(subprocess.check_output(['dotnet','bin/Release/net10.0/References.dll'],
                          cwd=root,env=dict(os.environ,DOTNET_TieredCompilation='0'),timeout=60))


def experiment():
    examples = list(references.cases())
    report = dict(examplesHash=rooms.stamp(examples),comparisons=len(examples),
                  harnessHash=rooms.stamp(harness()),tieredCompilation=False,candidates={})
    for name in ('firstRepeat',*NAMES):
        files = assemble(name)
        failure = cursor.compare(files,examples)
        if failure:
            if name != 'firstRepeat':
                raise ValueError((name,failure))
            report['rejected'] = dict(firstRepeat=failure)
            continue
        if name == 'firstRepeat':
            raise ValueError('Order mutation survived')
        report['candidates'][name] = dict(clientHash=rooms.stamp(files),**measure(files))
    report['cursorEvidence'] = cursor.load(cursor.project())[1]
    report['digest'] = rooms.stamp(report)
    return report


def select(goal):
    contract = dict(goal)
    budget = contract.pop('budget')
    if contract != prompt.parse(prompt.REFERENCE_INTENT):
        raise ValueError('Unsupported measured contract')
    report = json.loads(RECORD.read_text())
    digest = report.pop('digest')
    examples = list(references.cases())
    if (digest != rooms.stamp(report) or report['harnessHash'] != rooms.stamp(harness())
            or report['examplesHash'] != rooms.stamp(examples) or report['comparisons'] != len(examples)
            or report['cursorEvidence'] != cursor.resolve(goal,cursor.project())[1]):
        raise ValueError('Stale performance evidence')
    decisions = {}
    options = []
    for name in NAMES:
        entry = report['candidates'][name]
        files = assemble(name)
        if entry['clientHash'] != rooms.stamp(files):
            raise ValueError('Changed measured client')
        rows = [row for row in entry['results'] if row['n'] == budget['size']]
        if not rows:
            decisions[name] = dict(status='unmeasured')
            continue
        if sorted(row['shape'] for row in rows) != ['early','late','unique']:
            raise ValueError('Incomplete measurement set')
        ns = max(row['medianNs'] for row in rows)
        allocated = max(row['allocatedBytes'] for row in rows)
        failed = []
        if ns > budget['maxMedianNs']:
            failed.append('time')
        if allocated > budget['maxAllocatedBytes']:
            failed.append('allocation')
        decisions[name] = dict(worstMedianNs=ns,allocatedBytes=allocated,exceeded=failed)
        if not failed:
            options.append((ns,allocated,name,files))
    node = dict(contract=goal,measurements=digest,candidates=decisions)
    if not options:
        return dict(node,route='outsideEvidence'),None
    _,_,name,files = min(options)
    entry = report['candidates'][name]
    node.update(route='retrieved',implementation=name,evidence='tested',clientHash=entry['clientHash'],
                environment={k:entry[k] for k in ('runtime','os','architecture')})
    if name == 'cursor':
        node['cursorEvidence'] = report['cursorEvidence']
    return node,files


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))
