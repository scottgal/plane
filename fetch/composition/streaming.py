"""Whole-document verification with bounded private staging for one fixed interval."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

from assumptions import digest, experiment
from recompose import challenge, handoff, requested
from run import FETCH, HERE, OriginWithPattern, ThreadingHTTPServer

SOURCE = HERE/'stream'
OBLIGATIONS = {'Intersection','CopyBounds','Release'}


def compile_reader(work, sdk, name, native=False):
    work.mkdir()
    source = {'Whole':'Whole', 'Streamed':'Reader'}[name]
    shutil.copy(FETCH/'Fetch.csproj', work/'Fetch.csproj')
    for stem in ('Program', source):
        shutil.copy(SOURCE/(stem+'.cs.txt'), work/(stem+'.cs'))
    if name == 'Streamed' and not native:
        shutil.copy(SOURCE/'Proof.cs.txt',work/'Proof.cs')
    cmd = [sdk,'publish' if native else 'build',work/'Fetch.csproj','-c','Release',
           '-p:NativeClient=true','-p:AssemblyName=reader','-warnaserror','-o',work/'out']
    if not native:
        cmd.append('-p:PublishAot=false')
    subprocess.run(cmd, check=True, stdout=sys.stderr, timeout=180)
    exe = work/'out'/('reader' if native else 'reader.dll')
    return ([exe] if native else [sdk,exe]), digest(exe.read_bytes())


def prove(root, dll, core):
    results = {}
    for name in sorted(OBLIGATIONS):
        raw = subprocess.check_output([root/'tools/dotnet-prove',dll,'--corelib',core,
                                       '--only',name,'--report','json'],timeout=60)
        report = json.loads(raw)
        if report['error'] or len(report['checks']) != 1:
            raise ValueError(report)
        row = report['checks'][0]
        if not row['signature'].startswith('Proof::'+name+'(') or row['status'] != 'proved':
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

    for width in (1,3,4,5,7,8,11,12,13):
        case(f'split-{width}',payload[:97],True,f'split-{width}')
    case('exact',payload[:12],True)
    case('short',payload[:11],False)
    case('empty',b'',False)
    case('interrupted',payload,False,'interrupt')
    case('oversize',payload+b'x',False)
    case('watch',payload,True,'watch')
    case('lastByteChanged',payload[:-1]+bytes([payload[-1]^1]),False,'watch',digest(payload))
    return dict(allocatedBytes=allocated, outcomes=results)


def select(recipe, rows):
    for name in recipe['preference']:
        row = rows.get(name)
        samples = row.get('allocatedBytes', []) if row else []
        if (len(samples) != 5 or any(type(n) != int or n <= 0 for n in samples)
                or max(samples) > recipe['maxAllocatedBytes']):
            continue
        if name == 'Streamed' and row.get('proofs') != dict.fromkeys(OBLIGATIONS,'proved'):
            continue
        if row.get('outcomes') == EXPECTED:
            return name
    return None


EXPECTED = {k:'correct' for k in ('stable','delay','beforeUse','exact','watch')}
EXPECTED.update({f'split-{n}':'correct' for n in (1,3,4,5,7,8,11,12,13)})
EXPECTED.update({k:'rejected' for k in ('wrongPin','short','empty','interrupted','oversize','lastByteChanged')})


def run(root,sdk,core,base):
    recipe = json.loads((SOURCE/'recipe.json').read_text())
    if recipe['range'] != [4,12]:
        raise ValueError('Only the reviewed interval is supported')
    original = experiment(root,sdk,core,base)
    publisher = original['steps']['freshObservation']['required']['assembly']
    payload = (root/'isolated/pinned/page').read_bytes()
    rows = {}
    for name in recipe['preference']:
        work = root/name
        command, binary = compile_reader(work,sdk,name)
        row = probe(work,command,payload,recipe)
        row['binary'] = binary
        if name == 'Streamed':
            row['proofs'] = prove(root,command[-1],core)
        rows[name] = row
    chosen = select(recipe,rows)
    if chosen != 'Streamed':
        raise ValueError(rows)
    work = root/'native'
    command,binary = compile_reader(work,sdk,chosen,True)
    native = probe(work,command,payload,recipe)
    if native['outcomes'] != EXPECTED or max(native['allocatedBytes']) > recipe['maxAllocatedBytes']:
        raise ValueError(native)
    return dict(recipe=recipe, publisher=publisher, payloadBytes=len(payload), candidates=rows,
                selected=chosen, native=dict(native,binary=binary),
                integration=handoff(root,sdk,base,publisher,command,digest(payload),recipe))


if __name__ == '__main__':
    OriginWithPattern.payload = bytes(range(256)) * 40960
    with ThreadingHTTPServer(('127.0.0.1',0),OriginWithPattern) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            print(json.dumps(run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],
                                 f'http://127.0.0.1:{http.server_port}'),indent=2))
        finally:
            http.shutdown()
