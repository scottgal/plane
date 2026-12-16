"""Whole-document verification with bounded private staging for a recipe-defined interval."""
import json
from hashlib import shake_256
from string import Template
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

from copy_site import accepts, inspect_copy, eligible_copy, reachability, solve_path, differences, predict_progress
from assumptions import digest, experiment
from recompose import challenge, handoff, requested
from run import FETCH, HERE, OriginWithPattern, ThreadingHTTPServer

SOURCE = HERE/'stream'
OBLIGATIONS = {'Intersection','CopyBounds','ByteOrder','Progress','Release'}


def interval(recipe):
    bounds = recipe['range']
    if (not isinstance(bounds, list) or len(bounds) != 2
            or any(type(x) != int for x in bounds)
            or not 0 <= bounds[0] < bounds[1] <= 10 * 1024 * 1024):
        raise ValueError('Expected a nonempty half-open interval within 10 MiB')
    return bounds


def render(stem, recipe):
    start, end = interval(recipe)
    template = Template((SOURCE/(stem+'.cs.txt')).read_text())
    return template.substitute(start=start, end=end, length=end-start)


TRANSFER_VARIANTS = {'accumulate','position','remaining'}
COUNT_VARIANTS = {'catchUp','underCount','matchedShort','rewriteCount'}
COPY_VARIANTS = {'shiftSource','shortCopy','rewriteCopy',*COUNT_VARIANTS}
GUARDS = {**dict.fromkeys(sorted(COPY_VARIANTS),'size == 4094'),
          'branch':'size == 4094', 'badBranch':'size == 4094',
          'rewrite':'offset == 4097', 'lateBranch':'offset == 4097', 'overWidth':'size == 4097', 'afterRange':'offset == 4100'}


def compile_reader(work, sdk, name, recipe, native=False, *, proof_recipe=None, mutation=None, observe=False):
    work.mkdir()
    source = {'Whole':'Whole', 'Streamed':'Reader'}[name]
    shutil.copy(FETCH/'Fetch.csproj', work/'Fetch.csproj')
    shutil.copy(SOURCE/'Program.cs.txt', work/'Program.cs')
    code = render(source, recipe)
    if mutation in COPY_VARIANTS or mutation in ('finalise','completionOnly','pendingOne','laterEarly',*TRANSFER_VARIANTS):
        # Modify the actual copy and its accounting independently.
        source, length, dest = 'Source(first, offset)', 'last - first', 'Destination(first, last)'
        marker = f'buffer.AsSpan({source}, {length})'
        limit = 4094 if mutation in ('rewriteCopy','rewriteCount') else 4095
        setup = (f'int delta;\n                if (size == 4094) delta = size - {limit};\n'
                 '                else delta = 0;\n                ')
        if mutation in ('catchUp','finalise','laterEarly'):
            setup = setup.replace('else delta = 0;', 'else delta = first - Start - copied;')
        if mutation in ('finalise','laterEarly'):
            setup = setup.replace('size - 4095', 'End - Start - copied - (last - first)')
        if mutation == 'laterEarly':
            setup = setup.replace('size == 4094', 'offset == 4093')
        if mutation == 'accumulate':
            setup = setup.replace('size == 4094) delta = size - 4095', 'last == End) delta = last - End')
        if mutation == 'position':
            setup = setup.replace('size - 4095','last - Start - copied - (last - first)')
            setup = setup.replace('else delta = 0;', 'else delta = first - Start - copied;')
        if mutation in ('completionOnly','pendingOne','remaining'):
            setup = ('int delta;\n                if (last == End) delta = End - Start - copied - (last - first);\n'
                     '                else delta = first - last;\n                ')
            if mutation == 'pendingOne':
                setup = setup.replace('first - last;', '1 - copied - (last - first);')
            if mutation == 'remaining':
                setup = setup.replace('first - last;', 'End - last - copied - (last - first);')
        if mutation in ('shiftSource','rewriteCopy'):
            source += ' + delta'
        if mutation in ('shortCopy','matchedShort','rewriteCopy'):
            length += ' + delta'
        if mutation in COUNT_VARIANTS or mutation in ('finalise','completionOnly','pendingOne','laterEarly',*TRANSFER_VARIANTS):
            code = code.replace('copied += last - first;', 'copied += last - first + delta;')
        if mutation == 'rewriteCopy':
            code = code.replace(f'result.AsSpan({dest})',f'result.AsSpan({dest} + delta)')
        code = code.replace(marker,setup + f'buffer.AsSpan({source}, {length})')
    elif mutation in ('temporary','overwrite',*GUARDS):
        marker = 'buffer.AsSpan(Source(first, offset), last - first)'
        code = code.replace('result.AsSpan(Destination(first, last))', 'result.AsSpan(target)')
        setup = 'var target = Destination(first, last);\n                '
        if mutation in GUARDS:
            rare = 'Destination(first, last)' if mutation == 'branch' else 'Destination(first, last) + 1'
            if mutation == 'rewrite':
                rare = 'Destination(first, last) + size - size'
            if mutation == 'lateBranch':
                rare = 'Destination(first, last) + size - 1'
            setup = (f'int target;\n                if ({GUARDS[mutation]}) target = {rare};\n'
                     '                else target = Destination(first, last);\n                ')
        if mutation == 'overwrite':
            setup += 'target = End - last - target + target;\n                '
        code = code.replace(marker, setup + marker)
    elif mutation == 'bypass':
        marker = 'buffer.AsSpan(Source(first, offset), last - first)'
        code = code.replace('result.AsSpan(Destination(first, last))', 'result.AsSpan(End - last)')
        code = code.replace(marker, '_ = Destination(first, last);\n                ' + marker)
    elif mutation == 'mirror':
        marker = 'Destination(int first, int last) => first - Start;'
        if code.count(marker) != 1:
            raise ValueError('Missing destination helper')
        code = code.replace(marker, 'Destination(int first, int last) => End - last;')
    if observe:
        # Temporary diagnostic twin. Keep these writes out of the selection binary.
        code = code.replace('buffer.AsSpan(', 'var observed = buffer.AsSpan(')
        code = code.replace('\n                    .CopyTo(', ';\n                observed.CopyTo(')
        code = code.replace('            }\n            offset += size;',
                            '                Console.Error.WriteLine($"{observed.Length} {copied} {Convert.ToHexStringLower(result)}");\n'
                            '            }\n            offset += size;')
    (work/(source+'.cs')).write_text(code)
    if name == 'Streamed' and not native:
        (work/'Proof.cs').write_text(render('Proof', proof_recipe or recipe))
    cmd = [sdk,'publish' if native else 'build',work/'Fetch.csproj','-c','Release',
           '-p:NativeClient=true','-p:AssemblyName=reader','-warnaserror','-o',work/'out']
    if not native:
        cmd.append('-p:PublishAot=false')
    subprocess.run(cmd, check=True, stdout=sys.stderr, timeout=180)
    exe = work/'out'/('reader' if native else 'reader.dll')
    return ([exe] if native else [sdk,exe]), digest(exe.read_bytes())


def prove(root, dll, core, refuted=()):
    results = {}
    for name in sorted(OBLIGATIONS):
        proc = subprocess.run([root/'tools/dotnet-prove',dll,'--corelib',core,
                                       '--only',name,'--report','json'],timeout=60,stdout=subprocess.PIPE)
        expected = 'refuted' if name in refuted else 'proved'
        if expected == 'proved':
            proc.check_returncode()
        report = json.loads(proc.stdout)
        if report['error'] or len(report['checks']) != 1:
            raise ValueError(report)
        row = report['checks'][0]
        if not row['signature'].startswith('Proof::'+name+'(') or row['status'] != expected:
            raise ValueError(row)
        results[name] = row['status']
    return results


def probe(work, command, payload, recipe):
    results = challenge(work,command,payload,recipe)
    path, output = work/'input', work/'output'
    path.write_bytes(payload)
    samples = subprocess.check_output([*command,path,digest(payload),'measure',output],text=True,timeout=30)
    allocated = list(map(int, samples.split()))
    if len(allocated) != 5 or min(allocated) <= 0:
        raise ValueError('Missing allocation measurements')

    def case(name, data, ok, schedule='stable', pin=None):
        path.write_bytes(data)
        output.unlink(missing_ok=True)
        if not ok and schedule != 'watch':
            output.write_bytes(b'previous')
        proc = subprocess.run([*command,path,pin or digest(data),schedule,output],timeout=30)
        expected = requested(recipe,data) if ok else (None if schedule == 'watch' else b'previous')
        actual = output.read_bytes() if output.exists() else None
        if proc.returncode != int(not ok) or actual != expected:
            raise ValueError((name,proc.returncode,actual))
        results[name] = 'correct' if ok else 'rejected'

    _, end = interval(recipe)
    # Distinct bytes across pages catch offsets that alias on the repeating publication.
    fixture = shake_256(b'plane split reads').digest(min(end + 85, len(payload)))
    for width in WIDTHS:
        case(f'split-{width}',fixture,True,f'split-{width}')
    case('exact',fixture[:end],True)
    case('short',fixture[:end-1],False)
    case('empty',b'',False)
    case('interrupted',payload,False,'interrupt')
    case('oversize',payload+b'x',False)
    case('watch',payload,True,'watch')
    case('lastByteChanged',payload[:-1]+bytes([payload[-1]^1]),False,'watch',digest(payload))
    return dict(interval=interval(recipe), allocatedBytes=allocated, outcomes=results)


def select(recipe, rows):
    for name in recipe['preference']:
        row = rows.get(name)
        samples = row.get('allocatedBytes', []) if row else []
        if (not row or row.get("interval") != interval(recipe)
                or len(samples) != 5 or any(type(n) != int or n <= 0 for n in samples)
                or max(samples) > recipe['maxAllocatedBytes']):
            continue
        if name == 'Streamed':
            if row.get('proofs') != dict.fromkeys(OBLIGATIONS,'proved'):
                continue
            if not eligible_copy(row.get('copySite'), interval(recipe),
                                 row.get('reachability'), row.get('differences')):
                continue
        if row.get('outcomes') == EXPECTED:
            return name
    return None


WIDTHS = (1,3,4,5,7,8,11,12,13,4093,4095,4096)
EXPECTED = {k:'correct' for k in ('stable','delay','beforeUse','exact','watch')}
EXPECTED.update({f'split-{n}':'correct' for n in WIDTHS})
EXPECTED.update({k:'rejected' for k in ('wrongPin','short','empty','interrupted','oversize','lastByteChanged')})


def order_control(root, sdk, core, recipe, mutation):
    work = root/mutation
    command, binary = compile_reader(work,sdk,'Streamed',recipe,mutation=mutation)
    expected = {'ByteOrder'} if mutation == 'mirror' else set()
    proofs = prove(root,command[-1],core,refuted=expected)
    site = inspect_copy(root, command[-1])
    if accepts(site) != (mutation == 'mirror') or site['destinationCalls'] != 1:
        raise ValueError(site)
    # The same bytes pass in one chunk, swap halves in two, and reverse in eight.
    data = bytes(range(256)) * 17
    path = work/'input'
    path.write_bytes(data)
    reference = requested(recipe,data)
    outputs = {}
    for width, expected in [(2050,reference), (4096,reference[4:]+reference[:4]), (1,reference[::-1])]:
        output = work/str(width)
        subprocess.run([*command,path,digest(data),f'split-{width}',output],check=True,timeout=20)
        actual = output.read_bytes()
        if actual != expected:
            raise ValueError((width,actual,expected))
        outputs[width] = actual.hex()
    return dict(binary=binary, proofs=proofs, copySite=site, reference=reference.hex(), outputs=outputs)


def branch_control(root,sdk,core,recipe,payload,mutation):
    work = root/mutation
    cmd, binary = compile_reader(work,sdk,'Streamed',recipe,mutation=mutation)
    row = dict(binary=binary, proofs=prove(root,cmd[-1],core),
               copySite=inspect_copy(root,cmd[-1]), **probe(work,cmd,payload,recipe))
    guard = GUARDS[mutation]
    site = row['copySite']
    expected = {guard:mutation == 'branch', guard.replace('==','!='):mutation not in COPY_VARIANTS}
    if site['paths'] != expected or row['outcomes'] != EXPECTED:
        raise ValueError(site)
    paths = reachability(site,interval(recipe))
    if paths:
        row['reachability'] = paths
    checks = differences(site,interval(recipe),paths)
    if checks:
        row['differences'] = checks
    good = mutation not in ('badBranch','lateBranch','shiftSource','shortCopy','underCount','matchedShort','catchUp')
    if (select(recipe,{'Streamed':row}) == 'Streamed') != good:
        raise ValueError('Unexpected branch decision')
    if paths and paths[guard]['status'] == 'unsat':
        return row
    # Replay the distinguishing model first. Only then run the old
    # reachability-only model for comparison, without feeding it back.
    model = checks.get(guard)
    if model is None or model['status'] == 'unsat':
        model = paths.get(guard) or solve_path(guard,interval(recipe))
    tried = []
    for attempt in range(4):
        if model['status'] != 'sat':
            break
        accounting = mutation in COUNT_VARIANTS or mutation == 'shortCopy'
        if accounting:
            prediction = predict_progress(site,interval(recipe),read_plan(model),FIXTURE_LENGTH)
        trial = replay_model(work,cmd,recipe,model,attempt)
        expected_output = good or mutation == 'catchUp'
        if (trial['actual'] == trial['expected']) == expected_output:
            row['witness'] = trial
            if accounting:
                twin, twin_hash = compile_reader(root/(mutation+'Probe'),sdk,'Streamed',recipe,
                                                 mutation=mutation,observe=True)
                replay = replay_model(work,twin,recipe,model,'instrumented',observe=True)
                steps = replay.pop('steps')
                if replay != trial or len(steps) != 2:
                    raise ValueError('Unexpected diagnostic replay')
                observed = [(s['length'],s['counter']) for s in steps]
                predicted = [(s['length'],s['counter']) for s in prediction['steps']]
                if observed != predicted or prediction['release'] != (trial['actual'] is not None):
                    raise ValueError('Progress prediction disagrees with execution')
                row['prediction'] = prediction
                row['probe'] = dict(binary=twin_hash,steps=steps)
            if not good and (model['offset'], model['size']) != (paths[guard]['offset'], paths[guard]['size']):
                row['reachabilityTrial'] = replay_model(work,cmd,recipe,paths[guard],'baseline')
            return row
        if good:
            raise ValueError('Correct control changed bytes')
        row.setdefault('matchingTrials',[]).append(trial)
        tried.append((model['offset'],model['size']))
        model = differences(site,interval(recipe),paths,exclude=tried)[guard]
    raise ValueError('Expected counterexample missing within four trials')


def read_plan(model):
    offset, size = model['offset'], model['size']
    if (model['status'] != 'sat' or type(offset) != int or type(size) != int
            or offset < 0 or not 1 <= size <= 4096 or offset + size > 10485760):
        raise ValueError('Invalid read model')
    full, tail = divmod(offset,4096)
    return [4096]*full + ([tail] if tail else []) + [size]


def check_trace(plan, trace, length):
    position = 0
    for index, (offset,size) in enumerate(trace):
        expected = plan[index] if index < len(plan) else min(4096,length-position)
        if offset != position or size != expected or (size == 0 and index != len(trace)-1):
            raise ValueError('Observed read differs from schedule')
        position += size
    if len(trace) <= len(plan) or trace[-1] != [length,0]:
        raise ValueError('Incomplete read trace')


FIXTURE_LENGTH = 256 * 17


def replay_model(work,cmd,recipe,model,attempt,observe=False):
    trial = replay_plan(work,cmd,recipe,read_plan(model),attempt,observe)
    return dict(offset=model['offset'],width=model['size'],**trial)


def replay_plan(work,cmd,recipe,plan,attempt,observe=False):
    data = bytes(range(256)) * (FIXTURE_LENGTH // 256)
    if sum(plan) > len(data) or interval(recipe)[1] > len(data):
        raise ValueError('Model exceeds replay fixture')
    path, output = work/'challenge', work/f'witness-{attempt}'
    path.write_bytes(data)
    schedule = 'plan-' + ','.join(map(str,plan))
    proc = subprocess.run([*cmd,path,digest(data),schedule,output],text=True,stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE if observe else None,timeout=20)
    if proc.returncode not in (0,1) or output.exists() != (proc.returncode == 0):
        raise ValueError('Unexpected witness process or publication state')
    trace = [list(map(int,line.split())) for line in proc.stdout.splitlines()]
    check_trace(plan,trace,len(data))
    trial = dict(plan=plan,trace=trace,
                expected=requested(recipe,data).hex(),actual=output.read_bytes().hex() if output.exists() else None)
    if observe:
        trial['steps'] = [dict(length=int(n),counter=int(counter),staged=staged)
                          for n,counter,staged in (line.split() for line in proc.stderr.splitlines())]
    return trial


def run(root,sdk,core,base,mode):
    filename = {'--stream':'recipe.json', '--stream-crossing':'crossing.json'}[mode]
    recipe = json.loads((SOURCE/filename).read_text())
    interval(recipe)
    original = experiment(root,sdk,core,base)
    publisher = original['steps']['freshObservation']['required']['assembly']
    payload = (root/'isolated/pinned/page').read_bytes()
    rows = {}
    for name in recipe['preference']:
        work = root/name
        command, binary = compile_reader(work,sdk,name,recipe)
        row = probe(work,command,payload,recipe)
        row['binary'] = binary
        if name == 'Streamed':
            row['proofs'] = prove(root,command[-1],core)
            row['copySite'] = inspect_copy(root, command[-1])
        rows[name] = row
    chosen = select(recipe,rows)
    if chosen != 'Streamed':
        raise ValueError(rows)
    work = root/'native'
    command,binary = compile_reader(work,sdk,chosen,recipe,True)
    native = probe(work,command,payload,recipe)
    if native['outcomes'] != EXPECTED or max(native['allocatedBytes']) > recipe['maxAllocatedBytes']:
        raise ValueError(native)
    sources = {stem:digest(render(stem,recipe).encode()) for stem in ('Reader','Proof','Whole')}
    report = dict(recipe=recipe, sources=sources, publisher=publisher, payloadBytes=len(payload),
                  candidates=rows, selected=chosen, native=dict(native,binary=binary),
                  integration=handoff(root,sdk,base,publisher,command,digest(payload),recipe))
    if mode == '--stream-crossing':
        # Negative control. Keep the original reader but compile the new obligations against it.
        old = json.loads((SOURCE/'recipe.json').read_text())
        stale, binary = compile_reader(root/'stale',sdk,'Streamed',old,proof_recipe=recipe)
        report['staleReader'] = dict(interval=interval(old), binary=binary,
                                     proofs=prove(root,stale[-1],core,refuted=OBLIGATIONS - {'CopyBounds'}))
        report['mirroredReader'] = order_control(root,sdk,core,recipe,'mirror')
        report['bypassReader'] = order_control(root,sdk,core,recipe,'bypass')
        report['overwriteReader'] = order_control(root,sdk,core,recipe,'overwrite')
        work = root/'temporary'
        cmd, binary = compile_reader(work,sdk,'Streamed',recipe,mutation='temporary')
        temp = dict(binary=binary, proofs=prove(root,cmd[-1],core),
                    copySite=inspect_copy(root,cmd[-1]), **probe(work,cmd,payload,recipe))
        if temp['copySite']['matches'] or select(recipe,{'Streamed':temp}) != 'Streamed':
            raise ValueError('Expected a distinct, eligible temporary-local implementation')
        report['temporaryReader'] = temp
        for variant in GUARDS:
            report[variant] = branch_control(root,sdk,core,recipe,payload,variant)
    return report


if __name__ == '__main__':
    OriginWithPattern.payload = bytes(range(256)) * 40960
    with ThreadingHTTPServer(('127.0.0.1',0),OriginWithPattern) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            print(json.dumps(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],
                                 f'http://127.0.0.1:{http.server_port}',sys.argv[4]),indent=2))
        finally:
            http.shutdown()
