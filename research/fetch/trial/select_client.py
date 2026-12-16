"""Replay local NativeAOT evidence, optionally exporting a matching executable."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from statistics import median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROOFS = sorted(['Step', 'IncompleteNeverPublishes', 'CorruptionNeverPublishes', 'LengthAndLimit'])
INPUTS = ['web/publication.recipe.json', 'khloe/Program.cs', 'fetch/Program.cs',
          'fetch/Fetch.csproj', 'fetch/Proof.cs.txt', 'fetch/check.py',
          'fetch/Download.g.cs', 'fetch/trial/Probe.cs.txt', 'fetch/trial/run.sh']


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    return {name: digest((ROOT/name).read_bytes()) for name in INPUTS}


def source_hash(width):
    template = (HERE.parent/'Download.g.cs').read_bytes()
    return digest(template.replace(b'Width = 8192;', f'Width = {width};'.encode()))


def directory(rid, width):
    return HERE.parent/'bin'/'trial'/rid/str(width)


def collect(cpu, rid, sdk, runtime):
    rows = []
    for width in (4096, 8192):
        folder = directory(rid, width)
        checks = json.loads((folder/'proof.json').read_text())['checks']
        proofs = [c for c in checks if c['signature'].startswith('Proof::')]
        methods = sorted(c['method'] for c in proofs)
        if methods != PROOFS or any(c['status'] != 'proved' for c in proofs):
            raise ValueError('Incomplete IL proof')
        code = digest((folder/'Download.g.cs').read_bytes())
        if code != source_hash(width):
            raise ValueError('Unexpected generated source')
        binary = (folder/'plane-fetch').read_bytes()
        samples = [list(map(int, line.split())) for line in (folder/'samples').read_text().splitlines()]
        rows.append(dict(width=width, source=code, binary=digest(binary), bytes=len(binary),
                         proved=methods, samples=samples))
    return dict(target=dict(cpu=cpu, rid=rid, sdk=sdk, runtime=runtime), inputs=inputs(), candidates=rows)


def select(request, report):
    limits = request['limits']
    if (set(limits) != {'allocatedBytes', 'medianNs', 'binaryBytes'}
            or any(type(value) != int or value < 0 for value in limits.values())):
        raise ValueError('Expected nonnegative integer limits')
    if request['target'] != report.get('target') or report.get('inputs') != inputs():
        return dict(status='unknown')
    results = []
    if sorted(row.get('width', 0) for row in report['candidates']) != [4096, 8192]:
        return dict(status='unknown')
    for row in report['candidates']:
        width = row['width']
        samples = row.get('samples', [])
        if (not re.fullmatch('[a-f0-9]{64}', row.get('binary', ''))
                or row.get('source') != source_hash(width)
                or row.get('proved') != PROOFS or len(samples) != 30
                or any(len(pair) != 2 or any(type(x) != int or x <= 0 for x in pair) for pair in samples)
                or type(row.get('bytes')) != int or row['bytes'] <= 0):
            continue
        metrics = dict(allocatedBytes=max(a for a, _ in samples),
                       medianNs=median(t for _, t in samples), binaryBytes=row['bytes'])
        over = [k for k, v in metrics.items() if v > request['limits'][k]]
        results.append(dict(width=width, **metrics, over=over, binary=row['binary']))
    eligible = [r for r in results if not r['over']]
    if not eligible:
        return dict(status='over budget' if len(results) == 2 else 'unknown', results=results)
    # For a full-read MemoryStream, the widest eligible buffer needs the fewest reads.
    best = max(eligible, key=lambda r: r['width'])
    return dict(status='selected', width=best['width'], binary=best['binary'], results=results)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--collect', nargs=4)
    parser.add_argument('--report', type=Path, default=HERE/'observed.json')
    parser.add_argument('--request', type=Path, default=HERE/'budget.json')
    parser.add_argument('--export', type=Path)
    args = parser.parse_args()
    if args.collect:
        print(json.dumps(collect(*args.collect), indent=2))
        return
    request = json.loads(args.request.read_text())
    result = select(request, json.loads(args.report.read_text()))
    print(json.dumps(result, indent=2))
    if result['status'] != 'selected':
        raise SystemExit(1)
    if args.export:
        folder = directory(request['target']['rid'], result['width'])
        binary = (folder/'plane-fetch').read_bytes()
        if digest(binary) != result['binary']:
            raise SystemExit('Binary differs from measured candidate')
        with args.export.open('xb') as out:
            out.write(binary)
        args.export.chmod(0o755)


if __name__ == '__main__':
    main()
