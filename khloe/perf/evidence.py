"""Keep benchmark observations scoped to the exact experiment."""
import argparse
import hashlib
import json
import math
import re
from statistics import median
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOST = ('RuntimeVersion', 'Architecture', 'ProcessorName', 'OsVersion', 'LogicalCoreCount',
        'BenchmarkDotNetVersion', 'DotNetCliVersion', 'Configuration')
INPUTS = ('Bench.cs.txt','Bench.csproj','../prepare.sh','../../web/publication.recipe.json')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inputs():
    return {file: sha(HERE / file) for file in INPUTS}


def reviewed():
    hashes = re.findall(r'!= ([a-f0-9]{64})', (HERE/'../prepare.sh').read_text())
    if len(hashes) != 2:
        raise ValueError('expected two reviewed hashes')
    return dict(zip(('Projection.cs', 'Original.cs'), hashes))


def valid(case):
    values = case.get('iterationMeansNs', [])
    allocated = case.get('allocatedBytes')
    return (type(allocated) is int and allocated >= 0 and len(values) == 3 and
            all(type(x) in (int, float) and x > 0 and math.isfinite(x) for x in values))


def collect(folder):
    report = folder / 'BenchmarkDotNet.Artifacts/results/Readers-report-full.json'
    raw = json.loads(report.read_text())
    env = {k: raw['HostEnvironmentInfo'][k] for k in HOST}
    if sha(folder/'Program.cs') != sha(HERE/'Bench.cs.txt') or sha(folder/'Bench.csproj') != sha(HERE/'Bench.csproj'):
        raise ValueError('different benchmark harness')
    code = {name: sha(folder/name) for name in ('Projection.cs','Original.cs')}
    if code != reviewed():
        raise ValueError('unreviewed code')
    rows = []
    for case in raw['Benchmarks']:
        samples = case['Statistics']['OriginalValues']
        allocated = case['Memory']['BytesAllocatedPerOperation']
        rows.append(dict(method=case['Method'], size=int(case['Parameters'].split('=')[1]),
                         allocatedBytes=allocated, iterationMeansNs=samples))
    expected = {(m,s) for m in ('Source','Wide','Narrow') for s in (4096,1048576,10485761)}
    if not all(map(valid, rows)) or len(rows) != len(expected) or {(r['method'],r['size']) for r in rows} != expected:
        raise ValueError('wrong benchmark matrix')
    return dict(reportHash=sha(report), code=code, inputs=inputs(), environment=env,
                workload='ByteArrayContent', rows=rows)


def evaluate(request, reports):
    if set(request) != {'environment','workload','size','maxAllocatedBytes','maxMedianNs'}:
        raise ValueError('unsupported performance constraints')
    if any(type(request[k]) is not int or request[k] <= 0 for k in ('size','maxAllocatedBytes','maxMedianNs')):
        raise ValueError('expected positive integer budgets')
    current = inputs()
    code = reviewed()
    matching = {r['reportHash']:r for r in reports if r['inputs'] == current and r['code'] == code
                and r['environment'] == request['environment'] and r['workload'] == request['workload']}
    result = {}
    for method in ('Source','Wide','Narrow'):
        groups = [[row for row in r['rows'] if row['method'] == method and row['size'] == request['size']]
                  for r in matching.values()]
        if len(groups) < 2 or any(len(g) != 1 or not valid(g[0]) for g in groups):
            result[method] = dict(status='unknown')
            continue
        cases = [g[0] for g in groups]
        allocation = max(c['allocatedBytes'] for c in cases)
        latency = max(median(c['iterationMeansNs']) for c in cases)
        failures = []
        if allocation > request['maxAllocatedBytes']:
            failures.append('allocation')
        if latency > request['maxMedianNs']:
            failures.append('time')
        result[method] = dict(status='over budget' if failures else 'within observed budget',
                              reasons=failures, maxRunAllocatedBytes=allocation, maxRunMedianNs=latency)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collect', type=Path, nargs='+')
    parser.add_argument('--request', type=Path, default=HERE/'budget.json')
    parser.add_argument('--reports', type=Path, default=HERE/'observations.json')
    args = parser.parse_args()
    if args.collect:
        answer = [collect(folder) for folder in args.collect]
    else:
        answer = evaluate(json.loads(args.request.read_text()), json.loads(args.reports.read_text()))
    print(json.dumps(answer, indent=2, allow_nan=False))
