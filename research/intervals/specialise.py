"""Search for a short scalar equivalent of the assembled salon client."""
import argparse
from itertools import combinations
import json
from pathlib import Path
import subprocess
import tempfile

from acceptance import stamp
from boxes import extract
from discover import distinguish, predict
from salon import (HERE, MAX, TEMPLATES, assess, bindings, client, examples,
                   expected, run_client, write_client)


def atoms():
    yield 'a == b', '(= ay by)'
    for left,right in [('s','t'),('t','s')]:
        x,y = ('a','b') if left == 's' else ('b','a')
        duration = 'm' if right == 't' else 'n'
        for op in ('<','<='):
            yield f'{left} {op} {right}', f'({op} {x}x {y}x)'
            yield f'{left} {op} {right} + {duration}', f'({op} {x}x (+ {y}x {y}w))'


def minimise(model, request):
    terms = dict(atoms())
    target = f"(let {bindings(request['layout'],request['stride'])} {model})"
    domain = '(and '+ ' '.join(
        f'(<= 0 {k}x) (<= (+ {k}x {k}w) 1440) (<= 0 {k}y) (<= {k}y {MAX})'
        for k in 'ab') + ')'
    witnesses = []
    checked = 0
    for size in range(4):
        for group in combinations(terms,size):
            if any(all(values[key] for key in group) != values['target'] for values in witnesses):
                continue
            proposal = '(and '+' '.join(terms[k] for k in group)+')' if group else 'true'
            status,case = distinguish(f'(and {domain} (distinct {target} {proposal}))','false')
            checked += 1
            if status == 'unsat':
                return dict(expression=' && '.join(group) or 'true', solverChecks=checked,
                            counterexamples=len(witnesses))
            if status != 'sat':
                raise ValueError('Unresolved equivalence')
            witnesses.append(predict(dict(terms,target=target),case))
    raise ValueError('No equivalent within the grammar')


def shrink(base, expression):
    code = base['Calendar.cs']
    start = code.index('public readonly record')
    prefix = code[start:code.index('    private const int Stride')]
    guard = code[code.index('        if (item.Start'):code.index('        return new(new(')].strip()
    guard = guard.replace(' || item.Technician > MaximumTechnician','')
    names = dict(zip('asnbtm', ('techA','startA','durationA','techB','startB','durationB')))
    readable = ' '.join(names.get(token,token) for token in expression.split())
    source = prefix + f"""    private static void Validate(Appointment item)
    {{
        {guard}
    }}

    internal static bool Decide(int techA, int startA, int durationA, int techB, int startB, int durationB) =>
        {readable};

    public static bool Clash(Appointment first, Appointment second)
    {{
        Validate(first);
        Validate(second);
        return Decide(first.Technician, first.Start, first.Duration,
                      second.Technician, second.Start, second.Duration);
    }}
}}
"""
    return {**{k:v for k,v in base.items() if k!='Records.cs'}, 'Calendar.cs':source}


def measure(base, reduced, prover):
    old = base['Calendar.cs']
    files = dict(reduced)
    files.update({'Records.cs':base['Records.cs'],
                  'Original.cs':old[:old.index('public readonly record')]+old[old.index('public static class'):].replace('class Calendar','class Original'),
                  'Program.cs':(TEMPLATES/'Measure.cs.txt').read_text(),
                  'Proof.cs':(TEMPLATES/'Proof.cs.txt').read_text()})
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        write_client(files,root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,check=True,
                       stdout=subprocess.DEVNULL,timeout=90)
        dll = root/'bin/Release/net10.0/Salon.dll'
        runtime, first, second = subprocess.check_output(['dotnet',dll],text=True).splitlines()
        before, hits = map(int,first.split())
        after, other = map(int,second.split())
        result = subprocess.run([prover,dll,'--replay','--timeout','10','--report','json'],
                                capture_output=True,text=True,timeout=45)
        report = json.loads(result.stdout)
        checks = {r['method']:r['status'] for r in report['checks']}
        if result.returncode or report['error'] or checks.get('SameTechnicianAndSharedMinute')!='proved':
            raise ValueError(report)
        if hits != other or not hits:
            raise ValueError('Measurement workloads diverged')
        return dict(runtime=runtime,calls=128000,hits=hits,originalBytes=before,
                    specialisedBytes=after,il=checks)


def build(prover, emit=None):
    prior = json.loads((TEMPLATES/'derived.json').read_text())['checked']
    record, = [r for p in (HERE/'generated').glob('*.json')
               if (r:=json.loads(p.read_text()))['digest']==prior['parent']]
    request = prior['request']
    if request['maximumTechnician'] != MAX or assess(record,request)!=prior:
        raise ValueError('Unverified baseline')
    code = record['entry']['source']
    base = client(code,request)
    model = extract(code)['model']
    result = minimise(model,request)
    reduced = shrink(base,result['expression'])
    cases = list(examples(MAX))+[(MAX,0,1,MAX-1,0,1),(MAX,0,1,MAX,0,1)]
    if run_client(reduced,cases) != [expected(c,MAX) for c in cases]:
        raise ValueError('Compiled specialisation failed')
    metrics = measure(base,reduced,prover)
    if emit:
        emit.mkdir(parents=True,exist_ok=False)
        write_client(reduced,emit)
    return dict(parent=prior['clientHash'], clientHash=stamp(reduced), **result,
                compiledCases=len(cases), **metrics)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prover',default='dotnet-prove')
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.prover,args.emit),indent=2))
