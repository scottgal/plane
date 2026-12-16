"""Infer observable fields from small managed parent projections."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

from contracts import run as run_children, select_contract
from streaming import FETCH, SOURCE, digest


def projections(text):
    bodies = {}
    for body, owner, name in re.findall(
            r'(?ms)^\s*\.method\b((?:(?!\.method\b).)*?)// end of method (Reading|Parents)::(\S+)',text):
        if name in bodies:
            raise ValueError('Ambiguous method')
        ops = re.findall(r'(?m)^\s*IL_[0-9a-f]+: (.+)$',body)
        if owner == 'Reading' and name == '.ctor':
            if ops != ['ldarg.0','ldarg.1','stfld uint8[] Reading::Data',
                       'ldarg.0','ldarg.2','stfld int32[] Reading::Counts','ldarg.0',
                       'call instance void [System.Runtime]System.Object::.ctor()','ret']:
                raise ValueError('Unrecognised field mapping')
        elif (owner != 'Parents' or not re.match(
                r'\s*(public|private) hidebysig static\s+class Reading '+re.escape(name)+
                r' \(\s*class Reading \w+\s*\) cil managed',body) or '.try' in body):
            raise ValueError('Unsupported parent signature')
        bodies[name] = ops
    del bodies['.ctor']
    return bodies


def infer(methods, entry):
    calls = []

    def visit(name, value, active):
        if name in active or len(calls) >= 32 or not isinstance(value,tuple):
            raise ValueError('Unknown call')
        calls.append(name)
        instructions = methods[name]
        if instructions[-1] != 'ret':
            raise ValueError('Unknown exit')
        stack = []
        for op in instructions[:-1]:
            if op == 'ldarg.0':
                stack.append(value)
            elif op == 'ldnull':
                stack.append(None)
            elif op in ('ldfld uint8[] Reading::Data','ldfld int32[] Reading::Counts'):
                record = stack.pop()
                if not isinstance(record,tuple):
                    raise ValueError('Unknown receiver')
                stack.append(record[0 if op.endswith('::Data') else 1])
            elif op == 'newobj instance void Reading::.ctor(uint8[], int32[])':
                counts, data = stack.pop(), stack.pop()
                if data != 'bytes' or counts not in ('progress',None):
                    raise ValueError('Unknown fields')
                stack.append((data,counts))
            elif call := re.fullmatch(r'call class Reading Parents::(\w+)\(class Reading\)',op):
                stack.append(visit(call[1],stack.pop(),active | {name}))
            else:
                raise ValueError(op)
        result, = stack
        return result

    try:
        result = visit(entry,('bytes','progress'),set())
        contract = {('bytes',None):'finalOutput',('bytes','progress'):'perCopy'}[result]
    except (KeyError,IndexError,ValueError,TypeError):
        contract = None
    return dict(calls=calls,required=contract)


def choose(methods, entry, recipe, rows):
    inference = infer(methods,entry)
    required = inference['required']
    selected = select_contract(recipe,rows,required) if required else None
    return dict(**inference,selected=selected)


def run(root,sdk,core):
    work = root/'parents'
    work.mkdir()
    shutil.copy(FETCH/'Fetch.csproj',work/'Fetch.csproj')
    shutil.copy(SOURCE/'Parents.cs.txt',work/'Program.cs')
    subprocess.run([sdk,'build',work/'Fetch.csproj','-c','Release','-warnaserror',
                    '-p:NativeClient=true','-p:PublishAot=false','-o',work/'out'],
                   stdout=sys.stderr,check=True,timeout=90)
    dll = work/'out/plane-fetch.dll'
    text = subprocess.check_output([root/'tools/ilspycmd','--disable-updatecheck','-il','-t',
                                    'Parents',dll],text=True,timeout=30)
    methods = projections(text)
    entries = ['Download','History','Unsupported']
    children = run_children(root,sdk,core)
    rows,recipe = children['candidates'],children['recipe']
    decisions = {entry:choose(methods,entry,recipe,rows) for entry in entries}

    def consume(entry, child):
        results = []
        for replay in rows[child]['replays']:
            counts = [step['counter'] for step in replay['steps']]
            data, samples = subprocess.check_output(
                [sdk,dll,entry,replay['actual'],','.join(map(str,counts))],
                text=True,timeout=20).splitlines()
            total = 0
            expected = []
            for step in replay['steps']:
                total += step['length']
                expected.append(total)
            results.append(dict(plan=replay['plan'],data=data,counts=samples,
                                correct=data == replay['expected'] and samples == (
                                    '-' if entry == 'Download' else ','.join(map(str,expected)))))
        return results

    for entry,decision in decisions.items():
        if decision['selected']:
            decision['outputs'] = consume(entry,decision['selected'])
            if not all(r['correct'] for r in decision['outputs']):
                raise ValueError(decision)
    control = consume('History','finalise')
    if all(r['correct'] for r in control):
        raise ValueError('Missing observable progress difference')
    return dict(parentBinary=digest(dll.read_bytes()),methods=methods,decisions=decisions,
                historyWithFinalise=control,children=children)


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]),indent=2))
