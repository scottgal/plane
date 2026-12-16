"""Infer observable fields from small managed parent projections."""
from pathlib import Path
import json
import re
import shutil
import subprocess
import sys

from symbolic import implication
from contracts import run as run_children, select_contract
from streaming import FETCH, SOURCE, digest


def projections(text):
    bodies = {}
    for body, owner, name in re.findall(
            r'(?ms)^\s*\.method\b((?:(?!\.method\b).)*?)// end of method (Reading|Parents)::(\S+)',text):
        if name in bodies:
            raise ValueError('Ambiguous method')
        lines = re.findall(r'(?m)^\s*(IL_[0-9a-f]+): (.+)$',body)
        indices = {label:i for i,(label,_) in enumerate(lines)}
        if len(indices) != len(lines):
            raise ValueError('Duplicate IL label')
        ops = [re.sub(r' IL_[0-9a-f]+$',lambda m: ' #'+str(indices[m[0].strip()]),op)
               for _,op in lines]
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


# The replay adapter supplies a nonempty history for every successful read.
OPERANDS = {
    ('ldarg.0','ldfld int32[] Reading::Counts','ldc.i4.0','ldelem.i4'): 'count',
    ('ldarg.0','ldfld uint8[] Reading::Data','ldlen','conv.i4'): 'length',
}


def comparison(instructions):
    """Decode either operand order of the supported equality branches."""
    operands = []
    index = 0
    while len(operands) < 2:
        for loads,term in OPERANDS.items():
            if tuple(instructions[index:index+len(loads)]) == loads:
                operands.append(term)
                index += len(loads)
                break
        else:
            return None
    branch = re.fullmatch(r'(beq|bne.un)(?:\.s)? #(\d+)',instructions[index])
    if not branch or set(operands) != {'count','length'}:
        raise ValueError('Unknown comparison')
    return operands,branch[1],index+1,int(branch[2])


def infer(methods, entry):
    calls = []
    guards = []

    def visit(name, value, active, complete):
        if name in active or len(calls) >= 32 or not isinstance(value,tuple):
            raise ValueError('Unknown call')
        calls.append(name)
        instructions = methods[name]
        guard = comparison(instructions)
        if guard:
            _,opcode,fallthrough,target = guard
            if value != ('bytes','progress'):
                raise ValueError('Missing history')
            if not fallthrough < target < len(instructions) or instructions[target-1] != 'ret':
                raise ValueError('Expected two returning arms')
            guards.append(name)
            taken = complete == (opcode == 'beq')
            instructions = instructions[target:] if taken else instructions[fallthrough:target]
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
                stack.append(visit(call[1],stack.pop(),active | {name},complete))
            else:
                raise ValueError(op)
        result, = stack
        return result

    try:
        # All supported conditions observe the same original values. Carry the
        # outcome through nested calls so repeated tests stay consistent.
        visible = {('bytes',None):'bytes',('bytes','progress'):'bytes+history',None:'withheld'}
        split = visible[visit(entry,('bytes','progress'),set(),False)]
        single = visible[visit(entry,('bytes','progress'),set(),True)] if guards else split
        if single == split == 'withheld':
            raise ValueError('No payload')
        if 'bytes+history' in (single,split):
            contract = 'perCopy'
        elif single != split:
            contract = 'firstComplete'
        else:
            contract = 'finalOutput'
        decision = dict(calls=list(dict.fromkeys(calls)),required=contract)
        if guards:
            decision['condition'] = dict(methods=list(dict.fromkeys(guards)),
                                         firstComplete=single,firstIncomplete=split)
        return decision
    except (KeyError,IndexError,ValueError,TypeError):
        return dict(calls=list(dict.fromkeys(calls)),required=None)


def choose(methods, entry, recipe, rows):
    inference = infer(methods,entry)
    required = inference['required']
    selected = select_contract(recipe,rows,required) if required else None
    return dict(**inference,selected=selected)


def choose_shared(methods, entries, recipe, rows, *, derive=False):
    parents = {entry:infer(methods,entry) for entry in entries}
    demands = {parent['required'] for parent in parents.values()}
    eligible = []
    support = {}
    if demands and demands.issubset(recipe['contracts']) and None not in demands:
        for name in recipe['preference']:
            row = rows.get(name)
            if not row or not row.get('binary'):
                continue
            # Recheck each premise once per candidate. Only fill gaps, never
            # override a recorded failure or an inconclusive result.
            evidence = row.get('contracts',{})
            keys = set(evidence) if derive else demands
            valid = sorted(k for k in keys if select_contract(recipe,{name:row},k) == name)
            sources = {}
            for target in sorted(demands):
                if target in valid:
                    sources[target] = target
                elif derive and target not in evidence:
                    for premise in valid:
                        if implication(premise,target)['status'] == 'proved':
                            sources[target] = premise
                            break
            if sources.keys() == demands:
                eligible.append(name)
                support[name] = sources
    selected = eligible[0] if eligible else None
    result = dict(parents=parents,eligible=eligible,selected=selected,
                  binary=rows[selected]['binary'] if selected else None)
    if derive:
        result['support'] = support
    return result


def compile_parents(root,sdk,role):
    source = (SOURCE/'Parents.cs.txt').read_text()
    marker = 'Report(Reading input) => Download(input);'
    if source.count(marker) != 1:
        raise ValueError('Expected one Report fixture')
    return compile_source(root,sdk,role,source.replace(marker,marker.replace('Download',role)))


def compile_source(root,sdk,role,source):
    work = root/('parents-'+role)
    work.mkdir()
    shutil.copy(FETCH/'Fetch.csproj',work/'Fetch.csproj')
    (work/'Program.cs').write_text(source)
    subprocess.run([sdk,'build',work/'Fetch.csproj','-c','Release','-warnaserror',
                    '-p:NativeClient=true','-p:PublishAot=false','-o',work/'out'],
                   stdout=sys.stderr,check=True,timeout=90)
    dll = work/'out/plane-fetch.dll'
    text = subprocess.check_output([root/'tools/ilspycmd','--disable-updatecheck','-il','-t',
                                    'Parents',dll],text=True,timeout=30)
    return dll,projections(text)


def run(root,sdk,core):
    dll,methods = compile_parents(root,sdk,'Download')
    entries = ['Download','History','SingleCopy','EitherWay','Unsupported']
    children = run_children(root,sdk,core)
    rows,recipe = children['candidates'],children['recipe']
    decisions = {entry:choose(methods,entry,recipe,rows) for entry in entries}

    def consume(entry, child, assembly=dll, oracle=None):
        oracle = oracle or entry
        results = []
        for replay in rows[child]['replays']:
            counts = [step['counter'] for step in replay['steps']]
            data, samples = subprocess.check_output(
                [sdk,assembly,entry,replay['actual'],','.join(map(str,counts))],
                text=True,timeout=20).splitlines()
            total = 0
            expected = []
            for step in replay['steps']:
                total += step['length']
                expected.append(total)
            # The independent oracle uses actual span lengths, never the
            # reader's reported count or the inferred requirement.
            payload = replay['expected']
            if oracle == 'SingleCopy' and expected[0] != len(bytes.fromhex(payload)):
                payload = 'withheld'
            history = ','.join(map(str,expected)) if oracle == 'History' else '-'
            results.append(dict(plan=replay['plan'],data=data,counts=samples,
                                correct=data == payload and samples == history))
        return results

    for entry,decision in decisions.items():
        if decision['selected']:
            decision['outputs'] = consume(entry,decision['selected'])
            if not all(r['correct'] for r in decision['outputs']):
                raise ValueError(decision)
    control = consume('History','finalise')
    indirect = consume('SingleCopy','finalise')
    coarse = consume('History','completionOnly')
    if all(r['correct'] for r in coarse):
        raise ValueError('Expected a visible count difference')
    if all(r['correct'] for r in control) or all(r['correct'] for r in indirect):
        raise ValueError('Missing observable progress difference')
    shared = []
    previous = None
    for role in ('Download','EitherWay','History','Unsupported'):
        assembly,current = (dll,methods) if role == 'Download' else compile_parents(root,sdk,role)
        if any(current[k] != ops for k,ops in methods.items() if k != 'Report'):
            raise ValueError('Unexpected change outside Report')
        state = choose_shared(current,['SingleCopy','Report'],recipe,rows)
        state.update(role=role,parentBinary=digest(assembly.read_bytes()),reportIL=current['Report'],
                     previous=previous,previousEligible=previous in state['eligible'] if previous else None)
        child = state['selected']
        if child:
            state['outputs'] = {entry:consume(entry,child,assembly,oracle)
                                for entry,oracle in [('SingleCopy','SingleCopy'),('Report',role)]}
            if not all(r['correct'] for group in state['outputs'].values() for r in group):
                raise ValueError(state)
        if role == 'History' and previous:
            state['staleReport'] = consume('Report',previous,assembly,role)
            if all(r['correct'] for r in state['staleReport']):
                raise ValueError('Expected stale selection to fail')
        shared.append(state)
        previous = child
    return dict(parentBinary=digest(dll.read_bytes()),methods=methods,decisions=decisions,shared=shared,
                historyWithFinalise=control,singleCopyWithFinalise=indirect,
                historyWithCompletionOnly=coarse,children=children)


if __name__ == '__main__':
    print(json.dumps(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3]),indent=2))
