"""Can a different caller use an existing proof by discharging its assumptions?"""
import argparse
from itertools import product
import json
from pathlib import Path
import subprocess
import tempfile

from acceptance import RULES, contract, stamp
from boxes import SOURCE, extract
from discover import FIELDS, distinguish, fingerprint, solve
from test_recipe import HERE, REVISION

TEMPLATES = HERE/'salon'
MAX = 2147483647
BASE = ("time", "technician", "constant")


def recipe(stride, maximum):
    if any(type(x) is not int or x < 0 or x > MAX for x in (stride,maximum)):
        raise ValueError('Expected non-negative Int32 parameters')
    return dict(operation='same technician and intersecting half-open appointments',
                dayMinutes=1440, stride=stride, maximumTechnician=maximum)


def projection(layout, start, duration, technician):
    if sorted(layout) != sorted(BASE):
        raise ValueError('Each projection role must occur once')
    roles = {'time': (start,duration), 'technician': (technician,'1'), 'constant': ('0','1')}
    return tuple(zip(*(roles[r] for r in layout)))


def bindings(layout, stride, case=None):
    # A symbolic spacing is used only for fixed inputs. Verification fixes
    # the spacing and leaves both appointments symbolic instead.
    terms = []
    for i,k in enumerate('ab'):
        tech,start,duration = (case[3*i:3*i+3] if case is not None
                               else (k+'y', k+'x', k+'w'))
        origins, sizes = projection(layout,start,duration,f'(* {stride} {tech})')
        terms.extend(f'({k}{f} {v})' for f,v in zip('xyzwdh',origins+sizes))
    return '('+' '.join(terms)+')'


def obligation(rule, request):
    # Reuse the twelve-variable solver. Before projection X, Y and width
    # represent start minute, technician number and duration respectively.
    stride = request['stride']
    maximum = request['maximumTechnician']
    valid = ' '.join(f'(and (<= 0 {k}x) (<= (+ {k}x {k}w) 1440) '
                     f'(<= 0 {k}y) (<= {k}y {maximum}) (= {k}z 0) (= {k}d 1) (= {k}h 1))'
                     for k in 'ab')
    domain = f'(and {valid})'
    if solve(f'(assert {domain})(check-sat)') != 'sat':
        raise ValueError('Empty or unresolved appointment domain')
    projected = bindings(request.get('layout',BASE),stride)
    fits = f'(and (<= (* {stride} ay) {MAX}) (<= (* {stride} by) {MAX}))'
    clash = '(and (= ay by) (< ax (+ bx bw)) (< bx (+ ax aw)))'
    candidate = f'(let {projected} {contract(rule)})'
    for question, failure in [('projection',f'(not {fits})'),
                              ('behaviour',f'(distinct {clash} {candidate})')]:
        status, case = distinguish(f'(and {domain} {failure})','false')
        if status == 'sat':
            values = dict(zip(FIELDS,case))
            return dict(status='refuted', obligation=question,
                        case=[values[k+f] for k in 'ab' for f in 'yxw'])
        if status != 'unsat':
            return dict(status='unknown',obligation=question)
    return dict(status='proved')


def expected(case, maximum):
    a,start,length,b,other,duration = case
    if not (0 <= a <= maximum and 0 <= b <= maximum and
            0 <= start < start+length <= 1440 and 0 <= other < other+duration <= 1440):
        return 'invalid'
    return 'clash' if a == b and max(start,other) < min(start+length,other+duration) else 'free'


def examples(maximum):
    items = [(t,s,e-s) for t in range(min(3,maximum+1)) for s in range(8) for e in range(s+1,9)]
    yield from (a+b for a,b in product(items, repeat=2))
    yield (maximum,0,1440,maximum,1439,1)
    yield (maximum,600,60,maximum,660,60)
    yield (0,0,0,0,0,1)
    yield (0,1439,2,0,0,1)
    yield (-1,0,1,0,0,1)
    yield (0,1,MAX,0,0,1)


def client(code, request):
    # Compile the same pinned records with the new adapter and predicate.
    records = SOURCE.read_text().split('// Axis-aligned geometry only:')[0]
    adapter = (TEMPLATES/'Calendar.cs.txt').read_text().replace('STRIDE',str(request['stride']))
    origins, sizes = projection(request.get('layout',BASE),'item.Start','item.Duration',
                                'checked(Stride * item.Technician)')
    adapter = adapter.replace('SIZES',', '.join(sizes)).replace('ORIGINS',', '.join(origins))
    adapter = adapter.replace('MAXIMUM',str(request['maximumTechnician'])).replace('PREDICATE',code)
    return {'Salon.csproj': """<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>""",
            'Records.cs': records, 'Calendar.cs': adapter,
            'Program.cs': (TEMPLATES/'Program.cs.txt').read_text(),
            'packing.LICENSE': (HERE/'generated/packing.LICENSE').read_text()}


def write_client(files, root):
    for name, text in files.items():
        (root/name).write_text(text)


def run_client(files, cases):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        write_client(files, root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       check=True,stdout=subprocess.DEVNULL,timeout=90)
        inputs = ''.join(','.join(map(str,case))+'\n' for case in cases)
        return subprocess.run(['dotnet','bin/Release/net10.0/Salon.dll'],cwd=root,input=inputs,
                              text=True,check=True,capture_output=True,timeout=30).stdout.splitlines()


def assess(record, request):
    entry = record['entry']
    rule = entry['rule']
    if (record['digest'] != stamp(entry) or entry['revision'] != REVISION or rule not in RULES
            or entry['contractHash'] != fingerprint(contract(rule)) or entry['attempts'][-1] != 'proved'
            or entry['testsPassed'] < 1 or entry['placements'] != 125):
        raise ValueError('Invalid prior evidence')
    model = extract(entry['source'])['model']
    if not model or fingerprint(model) != entry['modelHash']:
        raise ValueError('Source no longer yields the verified model')
    declared = recipe(request['stride'],request['maximumTechnician'])
    if 'layout' in request:
        declared['layout'] = request['layout']
    if request != declared:
        raise ValueError('Unsupported request')
    files = client(entry['source'],request)
    result = obligation(rule, request)
    maximum = request['maximumTechnician']
    if result['status'] == 'refuted':
        case = result['case']
        actual, = run_client(files,[case])
        wanted = expected(case,maximum)
        if actual == wanted:
            raise ValueError('Counterexample did not replay')
        result.update(expected=wanted,compiled=actual)
    elif result['status'] == 'proved':
        cases = list(examples(maximum))
        actual = run_client(files,cases)
        if actual != [expected(c,maximum) for c in cases]:
            raise ValueError('Compiled client differs from appointment oracle')
        result.update(status='reused',compiledCases=len(cases))
    return dict(request=request, requestHash=stamp(request), parent=record['digest'],
                parentRecipe=entry['recipeHash'], clientHash=stamp(files), **result)


def emit_checked(record, row, target):
    if row['status'] != 'reused':
        raise ValueError('No verified client')
    files = client(record['entry']['source'],row['request'])
    if stamp(files) != row['clientHash']:
        raise ValueError('Client changed after verification')
    target.mkdir(parents=True,exist_ok=False)
    write_client(files,target)


def search(maximum, directory, strides=(1,2), emit=None):
    records = [json.loads(p.read_text()) for p in sorted(directory.glob('*.json'))]
    attempts = []
    for stride in strides:
        request = recipe(stride,maximum)
        for record in records:
            row = assess(record,request)
            attempts.append(row)
            if row['status'] == 'reused':
                if emit is not None:
                    emit_checked(record,row,emit)
                return dict(status='reused',attempts=attempts)
    status = 'unresolved' if not attempts or any(r['status']=='unknown' for r in attempts) else 'noMatch'
    return dict(status=status,attempts=attempts)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stride',type=int,help='try just this spacing instead of searching')
    parser.add_argument('--maximum',type=int,default=1023)
    parser.add_argument('--emit',type=Path,help='write the checked client into a new directory')
    args = parser.parse_args()
    strides = (1,2) if args.stride is None else (args.stride,)
    print(json.dumps(search(args.maximum,HERE/'generated',strides,args.emit),indent=2))
