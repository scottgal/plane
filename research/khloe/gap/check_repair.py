"""Replay reviewed retries and simulate elimination in a bounded expression family."""
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys

from lookup import HERE, RECIPE, digest
from repair import BASE, MODEL, OPTIONS, pairs, witness


def reviewed():
    data = json.loads((HERE/'retries.json').read_text())
    if (data['model'], data['digest'], data['options']) != (MODEL['model'], MODEL['digest'], OPTIONS):
        raise ValueError('Changed generation setup')
    for name, point, text in pairs():
        run = data['runs'][name]
        expr = re.sub(r'^\s*=>\s*', '', run['answer']).strip()
        if (run['promptSha256'] != digest(text.encode()) or len(expr) > 512
                or not re.fullmatch(r'(?:count|length|limit|true|false|\(long\)|[!0()<>+ -]|&&|\|\||==|>=|<=)+', expr)):
            raise ValueError('Unexpected prompt or expression')
        yield name, point, expr


def space():
    for mask, cast, op in itertools.product(range(8), ['', '(long)'], ['>', '>=', '<=', '<']):
        checks = [x + ' < 0' for i, x in enumerate(['count','length','limit']) if mask & (1 << i)]
        yield ' || '.join(checks + [f'{cast}count + length {op} limit'])


def source(name, expr):
    return f'static class {name} {{ {RECIPE["signature"]} => {expr}; }}'


def fixture(expressions):
    program = (HERE/'Program.cs.txt').read_text()
    cases = '\n'.join(f'        "{n}" => {n}.Reject(count, length, limit),' for n in expressions)
    program = program[:program.index('        "SmallPlain"')] + cases + '\n' + program[program.index('        _ =>'):]
    calls = ''.join(f'Check("{n}", {n}.Reject);\n' for n in expressions)
    program = program[:program.index('Check("CoderPlain"')] + calls + program[program.index('void Check'):]
    for name, expr in expressions.items():
        program += source(name, expr) + f'''
static class Check{name}
{{
    [Prove]
    public static bool {name}(int count, int length, int limit) =>
        global::{name}.Reject(count, length, limit) == Oracle.Reject(count, length, limit);
}}
'''
    return program


def run(work):
    sdk = os.environ['DOTNET11']
    project = work/'Probe.csproj'
    project.write_text((HERE.parent/'il/Probe.csproj').read_text().replace('net10.0','net11.0'))
    program = work/'Program.cs'
    build = [sdk, 'build', project, '-c', 'Release', '-warnaserror']
    expressions = {}
    results = {}
    for name, point, expr in reviewed():
        program.write_text(fixture({name:expr}))
        proc = subprocess.run(build, stdout=subprocess.PIPE, text=True, timeout=90)
        if proc.returncode:
            codes = set(re.findall(r'error (CS\d+):', proc.stdout))
            if codes != {'CS0023'}:
                raise RuntimeError(proc.stdout)
            results[name] = dict(status='compile error', errors=sorted(codes))
        else:
            expressions[name] = expr

    family = {f'Guard{i}': expr for i, expr in enumerate(space())}
    expressions.update(family)
    program.write_text(fixture(expressions))
    subprocess.run(build, check=True, stdout=subprocess.DEVNULL)
    dll = work/'bin/Release/net11.0/Probe.dll'

    def execute(*args):
        return subprocess.check_output([sdk, dll, *map(str,args)], text=True, timeout=15).strip()

    def fails(name, point):
        outcome = execute(name, *point)
        if outcome not in ('confirmed', 'disagrees'):
            raise ValueError(outcome)
        return outcome == 'confirmed'

    errors = dict(line.split() for line in execute().splitlines())
    subprocess.run(['dotnet','tool','install','DotNetProve','--version','0.1.6','--tool-path',work/'tools'],
                   check=True, stdout=subprocess.DEVNULL)
    runtimes = subprocess.check_output([sdk,'--list-runtimes'], text=True)
    version, root = re.findall(r'Microsoft.NETCore.App (11\.\S+) \[(.+)\]', runtimes)[-1]
    cmd = [work/'tools/dotnet-prove',dll,'--corelib',Path(root)/version/'System.Private.CoreLib.dll',
           '--timeout','10','--report','json']
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, text=True, timeout=120)
    report = json.loads(proc.stdout)
    rows = {c['method']:c for c in report['checks']}
    if (proc.returncode != 1 or report['error'] or rows.keys() != expressions.keys()
            or len(report['checks']) != len(rows)):
        raise ValueError('Unexpected IL report')

    def check(name):
        row = rows[name]
        result = dict(status=row['status'], mismatches=int(errors[name]))
        if row['status'] == 'refuted':
            point = witness(row['message'])
            if not fails(name, point):
                raise ValueError('Unconfirmed solver witness')
            result['counterexample'] = point
        elif row['status'] != 'proved' or result['mismatches']:
            raise ValueError('Inconclusive result')
        return result

    for name, point, expr in reviewed():
        if name in expressions:
            results[name] = dict(check(name), fixedOriginal=not fails(name, point))

    # Simulate querying only the first survivor. Never rank by hidden grid scores.
    remaining = list(family)
    trace = []
    def eliminate(origin, point):
        remaining[:] = [n for n in remaining if not fails(n, point)]
        trace.append(dict(origin=origin, input=point, left=len(remaining)))

    for row in BASE['checks']:
        if row['method'].startswith('Small'):
            eliminate(row['method'], witness(row['message']))
    while remaining:
        name = remaining[0]
        result = check(name)
        if result['status'] == 'proved':
            return dict(assemblySha256=digest(dll.read_bytes()), corelib=version, retries=results,
                        control=dict(initial=len(family), trace=trace, selected=name,
                                     expression=family[name], **result))
        eliminate(name, result['counterexample'])
        if name in remaining:
            raise ValueError('Counterexample failed to eliminate candidate')
    raise ValueError('No survivor')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        report = run(Path(tmp))
        if sys.argv[1:] == ['--emit']:
            choice = report['control']
            print(source(choice['selected'], choice['expression']))
        else:
            print(json.dumps(report, indent=2))
