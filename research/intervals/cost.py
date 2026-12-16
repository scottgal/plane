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
MIXED = HERE/'mixed.json'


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


def measure(files,program=None):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        rooms.write_client({**files,'Program.cs':program or harness()},root)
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


def measured_mix(size,mix,base,entries):
    record = json.loads(MIXED.read_text())
    digest = record.pop('digest')
    if (digest != rooms.stamp(record) or record['measurements'] != base
            or record['harnessHash'] != rooms.stamp((HERE/'Mixed.cs.txt').read_text())
            or any(entries[name][k] != value for name in NAMES
                   for k,value in record['environment'].items())):
        raise ValueError('Stale mixed workload evidence')
    return find_batch(record['batches'],size,mix,digest,NAMES)


def find_batch(batches,size,mix,digest,names):
    for batch in batches:
        if batch['size'] == size and {k:v*10 for k,v in batch['counts'].items()} == mix:
            if set(batch['observedNs']) != set(names):
                raise ValueError('Incomplete batch measurements')
            return batch['observedNs'],digest
    return None,None


def select(goal, *, use_batches=True, variants=None):
    contract = dict(goal)
    budget = contract.pop('budget')
    if contract != prompt.parse(prompt.REFERENCE_INTENT):
        raise ValueError('Unsupported measured contract')
    if bool(variants) != budget.get('includeHybrids',False):
        raise ValueError('Candidate set differs from the requested recipe')
    names = variants.NAMES if variants else NAMES
    create = variants.assemble if variants else assemble
    report = json.loads((variants.RECORD if variants else RECORD).read_text())
    digest = report.pop('digest')
    examples = list(variants.cases() if variants else references.cases())
    if variants and report['mixedHash'] != rooms.stamp(variants.mixed_harness()):
        raise ValueError('Stale hybrid measurements')
    if (digest != rooms.stamp(report) or report['harnessHash'] != rooms.stamp(harness())
            or report['examplesHash'] != rooms.stamp(examples) or report['comparisons'] != len(examples)
            or report['cursorEvidence'] != cursor.resolve(goal,cursor.project())[1]):
        raise ValueError('Stale performance evidence')
    mix = budget.get('mixBasisPoints')
    if mix is not None and (set(mix) != {'early','late','unique'}
                            or any(type(v) is not int or v < 0 for v in mix.values())
                            or sum(mix.values()) != 10000):
        raise ValueError('Expected a complete workload in basis points')
    measured,receipt = None,None
    if mix and use_batches:
        if variants:
            measured,receipt = find_batch(report['batches'],budget['size'],mix,digest,names)
        else:
            measured,receipt = measured_mix(budget['size'],mix,digest,report['candidates'])
    decisions = {}
    options = []
    for name in names:
        entry = report['candidates'][name]
        files = create(name)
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
        if max(ns,measured[name] if measured else 0) > budget['maxMedianNs']:
            failed.append('time')
        if allocated > budget['maxAllocatedBytes']:
            failed.append('allocation')
        decisions[name] = dict(worstMedianNs=ns,allocatedBytes=allocated,exceeded=failed)
        # Weights only rank eligible sources. A rare slow case can still break the contract.
        score = ns
        if mix is not None:
            score = sum(row['medianNs'] * mix[row['shape']] for row in rows)
            decisions[name]['weightedEstimateNs'] = score / 10000
        if measured:
            score = measured[name]
            decisions[name]['measuredBatchNs'] = score
        if not failed:
            options.append((score,allocated,name,files))
    node = dict(contract=goal,measurements=digest,candidates=decisions)
    if measured:
        node.update(ranking='measuredBatch',batchEvidence=receipt)
    elif mix:
        node.update(ranking='weightedEstimate')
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
