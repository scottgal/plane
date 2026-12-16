"""Replace the handoff in a fresh composition when the path assumption fails."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

from assumptions import digest, experiment
from run import FETCH, HERE, OriginWithPattern, ThreadingHTTPServer, extract, pinned

SOURCE = HERE/'handoff'
# Only these reviewed snippets are executable. Eligibility comes from analysis and probes.
REVIEWED = {'CheckThenReopen', 'RecheckThenReopen', 'VerifyAtUse', 'Capture', 'Alias', 'MutateAlias',
            'DefensiveCopy', 'LateCopy', 'MutateCopy', 'EarlyCopy',
            'Shifted', 'Reversed', 'Inside', 'Outside', 'Nested'}
SCHEDULES = ('stable', 'wrongPin', 'delay', 'beforeUse')


def qualifies(recipe, row):
    flow = row.get('flow', {})
    size = row['payloadBytes']
    if (flow.get('status') != 'recognised' or flow.get('sha256') != row['source']
            or flow.get('covered') is not True or flow.get('originalPinInput') is not True
            or flow['checkedRange'] != dict(start=0,end=None,reversed=False)
            or size < flow['minimumLength']
            or (recipe['contract'] == 'deliver' and not flow['capturedBeforeDelay'])):
        return False
    start, end = recipe.get('range', [0,None])
    if end is not None and not 0 <= start < end <= size:
        return False
    if flow['returnedRange'] != dict(start=start,end=end,reversed=False):
        return False
    return sum(size if n is None else n for n in flow['retainedLengths']) <= recipe['maxRetainedBytes']


def requested(recipe, payload):
    return payload[slice(*recipe['range'])] if 'range' in recipe else payload


def select(recipe, evidence):
    policy = recipe['contract']
    if policy not in ('deliver','safe'):
        raise ValueError('Unknown contract')
    for name in recipe['preference']:
        row = evidence.get(name)
        if not row or not qualifies(recipe, row):
            continue
        outcomes = row['outcomes']
        if outcomes.get('stable') != 'correct' or outcomes.get('wrongPin') != 'rejected':
            continue
        allowed = {'correct'} if policy == 'deliver' else {'correct','rejected'}
        if all(outcomes.get(k) in allowed for k in ('delay','beforeUse')):
            return name
    return None


def render(name):
    if name not in REVIEWED:
        raise ValueError('Unreviewed candidate')
    template = (SOURCE/'Consumer.cs.txt').read_text()
    fragment = (SOURCE/(name+'.cs.txt')).read_text().strip()
    return template.replace('/*STRATEGY*/',fragment.replace('\n','\n    '))

def compose(work, sdk, name, native=False):
    source = render(name)
    work.mkdir()
    shutil.copy(FETCH/'Fetch.csproj', work/'Fetch.csproj')
    (work/'Program.cs').write_bytes(source.encode())
    cmd = [sdk,'publish' if native else 'build',work/'Fetch.csproj','-c','Release',
           '-p:NativeClient=true','-p:AssemblyName=plane-consumer','-warnaserror','-o',work/'out']
    if not native:
        cmd.append('-p:PublishAot=false')
    subprocess.run(cmd,check=True,stdout=sys.stderr,timeout=180)
    exe = work/'out'/('plane-consumer' if native else 'plane-consumer.dll')
    return ([exe] if native else [sdk,exe]), digest(source.encode()), digest(exe.read_bytes())


def challenge(work, command, payload, recipe):
    outcomes = {}
    pin = digest(payload)
    for point in SCHEDULES:
        folder = work/point
        folder.mkdir()
        path = folder/'page'
        output = folder/'received'
        path.write_bytes(payload)
        expected = '0'*64 if point == 'wrongPin' else pin
        result = subprocess.run([*command,path,expected,point,output],timeout=20)
        changed = point in ('delay','beforeUse')
        if path.read_bytes() != (bytes(len(payload)) if changed else payload):
            raise ValueError('Expected writer did not run at '+point)
        if result.returncode == 1 and not output.exists():
            outcomes[point] = 'rejected'
        elif result.returncode == 0 and output.is_file():
            data = output.read_bytes()
            outcomes[point] = 'correct' if data == requested(recipe,payload) and expected == pin else 'wrong bytes'
        else:
            raise ValueError('Unrecognised consumer result')
    return outcomes


def handoff(root, sdk, base, publisher, command, expected, recipe):
    # Exercise the selected binary directly on a fresh output of the unchanged publisher.
    dll = root/'original/bin/Release/net11.0/plane-fetch.dll'
    if digest(dll.read_bytes()) != publisher:
        raise ValueError('Publisher changed')
    work = root/'integration'
    work.mkdir()
    publication = pinned(work,sdk,dll,base)
    path = work/'pinned/page'
    received = work/'received'
    if publication['sourceDigest'] != expected:
        raise ValueError('Different pin')
    subprocess.run([*command,path,expected,'beforeUse',received],check=True,timeout=20)
    if received.read_bytes() != requested(recipe,OriginWithPattern.payload) or path.read_bytes() != bytes(len(OriginWithPattern.payload)):
        raise ValueError('Consumer did not preserve the verified payload')
    return dict(published=publication['targetDigest'], requested=digest(requested(recipe,OriginWithPattern.payload)), pathAfter=digest(path.read_bytes()),
                consumed=digest(received.read_bytes()))


def run(root, sdk, core, base, ranges=False):
    baseline = experiment(root, sdk, core, base)
    failed = baseline['steps']['changedBeforeRead']
    recipe = json.loads((SOURCE/('ranges.json' if ranges else 'recipe.json')).read_text())
    if failed['states']['handoff'] != 'refuted' or failed['states']['fetchDecision'] != 'proved':
        raise ValueError('Expected the handoff alone to fail')
    # The failed file is already lost. Start with the verified fresh publication.
    payload = (root/'isolated/pinned/page').read_bytes()
    if digest(payload) != failed['required']['expected']:
        raise ValueError('Fresh publication did not match the original pin')
    evidence = {}
    for name in recipe['preference']:
        work = root/name
        command, source, binary = compose(work,sdk,name)
        evidence[name] = dict(source=source, assembly=binary,
                              flow=extract(work/'Program.cs','handoff'), payloadBytes=len(payload),
                              outcomes=challenge(work,command,payload,recipe))
    current = recipe['current']
    chosen = select(recipe, {current:evidence[current]}) or select(recipe,evidence)
    result = dict(recipe=recipe, publisher=failed['required']['assembly'],
                  previousHandoff=failed['states']['handoff'], payloadBytes=len(payload),
                  pin=digest(payload), candidates=evidence, selected=chosen,
                  safeOnly=select(dict(recipe,contract='safe'),evidence),
                  noRetention=select(dict(recipe,maxRetainedBytes=0),evidence))
    if chosen is None:
        return result
    work = root/'selected'
    command, source, binary = compose(work,sdk,chosen,native=True)
    if source != evidence[chosen]['source']:
        raise ValueError('Selected source changed')
    outcomes = challenge(work,command,payload,recipe)
    if outcomes != evidence[chosen]['outcomes']:
        raise ValueError('Native behavioural divergence')
    result['native'] = dict(sha256=binary, outcomes=outcomes)
    result['integration'] = handoff(root,sdk,base,result['publisher'],command,result['pin'],recipe)
    return result


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',0), OriginWithPattern) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            result = run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],f'http://127.0.0.1:{http.server_port}', sys.argv[4:] == ['--ranges'])
            print(json.dumps(result,indent=2))
        finally:
            http.shutdown()
