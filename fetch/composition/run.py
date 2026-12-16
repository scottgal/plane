"""Check fixed .NET 11 adapter variants. Never change the application in place."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Thread

HERE = Path(__file__).resolve().parent
FETCH = HERE.parent
sys.path.insert(0, str(FETCH))
from check import Origin, ThreadingHTTPServer, OK

LEAVES = ('Step','IncompleteNeverPublishes','CorruptionNeverPublishes','LengthAndLimit')
GROUPS = {
    'reader': ('Step','ReaderDomain','ReaderStep','StageExit'),
    'release': (*LEAVES[1:], 'Publication'),
    'decision': ('reader','release','FromContracts','Oversize','CompleteRelease'),
    'fetchDecision': ('decision','DeniedPreserves','AllowedReplaces')
}
# Keep both methods unchanged. Only change how the caller supplies their inputs.
CASES = {
    'original': (None, set(), ['published','digest-mismatch','oversize']),
    'ignoreCompletion': (('complete,', 'true,'), {'Publication','Oversize'},
                         ['published','digest-mismatch','published']),
    'ignoreDigest': ((', matches)', ', true)'), {'Publication'},
                     ['published','published','oversize']),
    'denyAll': ((', matches)', ', false)'), {'Publication','CompleteRelease'},
                ['truncated','digest-mismatch','oversize'])
}


READER_CASES = {
    'falseSuccess': (('return (false, count, "")','return (true, count, "")'),
                     {'StageExit','Oversize'}, ['published','digest-mismatch','published']),
    'falseFailure': (('return (true, count, Convert','return (false, count, Convert'),
                     {'StageExit','CompleteRelease'}, ['oversize','oversize','oversize']),
    'resetCounter': (('count += size;', 'count = size;'),
                     {'ReaderStep'}, ['published','digest-mismatch','published'])
}


FLOW_CASES = {
    'ignoreDecision': (None, {'DeniedPreserves'}, ['published'] * 3),
    'invertDecision': (None, {'DeniedPreserves','AllowedReplaces'},
                       ['truncated','published','published']),
    'moveFirst': (None, {'DeniedPreserves'}, ['published','digest-mismatch','oversize'])
}


def extract(path, mode='stage'):
    tool = FETCH.parent/'bin/Release/net10.0/Plane.dll'
    row = json.loads(subprocess.check_output(['dotnet', tool, mode, path], timeout=30))
    if row['sha256'] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError('Source changed during analysis')
    return row


def aggregate(status):
    result = dict(status)
    for group, children in GROUPS.items():
        states = [result.get(k) for k in children]
        result[group] = ('refuted' if 'refuted' in states else
                         'proved' if all(s == 'proved' for s in states) else 'unknown')
    return {k:result[k] for k in GROUPS}


def prepare(work, change):
    work.mkdir()
    for name in ['Fetch.csproj','Download.g.cs']:
        shutil.copy(FETCH/name, work/name)
    shutil.copy(FETCH/'Proof.cs.txt', work/'Proof.cs')
    reader = work/'Download.g.cs'
    if work.name in READER_CASES:
        original = reader.read_text()
        if original.count(change[0]) != 1:
            raise ValueError('Reader mutation point changed')
        reader.write_text(original.replace(*change))
        change = None
    stage = extract(reader)
    if stage['status'] != 'recognised':
        raise ValueError(stage)
    text = (FETCH/'Program.cs').read_text()
    call = 'Download.CanPublish(result.Complete, result.Bytes, length, job.Matches(result.Digest))'
    if text.count('if (!'+call+')') != 1:
        raise ValueError('Review changed publication adapter')
    body = (call.replace('result.Complete','complete').replace('result.Bytes','bytes')
            .replace('length','declared').replace('job.Matches(result.Digest)','matches'))
    if change:
        if body.count(change[0]) != 1:
            raise ValueError('Mutation point changed')
        body = body.replace(*change)
    if work.name == 'ignoreDecision':
        first = text.index('if (!'+call+')')
        text = text[:first] + call + ';' + text[text.index('\n        token.Throw', first):]
    elif work.name == 'invertDecision':
        text = text.replace('if (!'+call+')', 'if ('+call+')')
    elif work.name == 'moveFirst':
        move = '        File.Move(stage, target, overwrite: true);\n'
        if text.count(move) != 1:
            raise ValueError('Move changed')
        text = text.replace(move, '').replace('        if (!'+call, move+'        if (!'+call)
    caller = work/'Program.cs'
    caller.write_text(text.replace(call,call.replace('Download.CanPublish','Connection.Allow')))
    flow = extract(caller, 'flow')
    if flow['status'] != 'recognised':
        raise ValueError((work.name, flow))
    template = (HERE/'Composition.cs.txt').read_text()
    update = {'accumulate':'count + size', 'replace':'size'}[stage['update']]
    (work/'Composition.cs').write_text(template.replace('/*CALL*/', body)
        .replace('/*EOF*/', json.dumps(stage['eofComplete']))
        .replace('/*REJECTED*/', json.dumps(stage['rejectedComplete']))
        .replace('/*UPDATE*/', update)
        .replace('/*DENIED*/', json.dumps(flow['denied']))
        .replace('/*ACCEPTED*/', json.dumps(flow['accepted'])))
    return stage, flow


def probe(work, sdk, dll, base, expected):
    results = []
    for i, (path, pin) in enumerate([('/ok',None),('/ok','0'*64),('/large',None)]):
        out = work/f'out{i}'
        out.mkdir()
        target = out/'page'
        target.write_bytes(b'previous')
        manifest = work/'batch.json'
        manifest.write_text(json.dumps([dict(name='page',url=base+path,sha256=pin)]))
        proc = subprocess.run([sdk,dll,manifest,out],capture_output=True,text=True,timeout=45)
        status = json.loads(proc.stdout)['status']
        data = target.read_bytes()
        published = status == 'published'
        replaced = data != b'previous'
        if replaced != (published or work.name == 'moveFirst'):
            raise ValueError((work.name, status, 'unexpected file effect'))
        if (status != expected[i] or proc.returncode != (0 if published else 1)
                or list(out.glob('*.part'))
                or (replaced and path == '/ok' and data != OK)
                or (replaced and path == '/large' and not (0 < len(data) <= 10485761 and not any(data)))):
            raise ValueError((work.name, path, status, len(data), proc.stderr))
        results.append(dict(status=status, targetBytes=len(data), replaced=replaced))
    if work.name == 'resetCounter' and results[-1]['targetBytes'] != 10485761:
        raise ValueError('Expected entire oversized payload')
    return results


def run(root, sdk, core, base):
    results = {}
    for name, (change, expected, outcomes) in {**CASES, **READER_CASES, **FLOW_CASES}.items():
        work = root/name
        stage, flow = prepare(work, change)
        subprocess.run([sdk,'build',work/'Fetch.csproj','-c','Release','-p:NativeClient=true',
                        '-p:PublishAot=false','-warnaserror','-v','quiet'],check=True,stdout=sys.stderr)
        dll = work/'bin/Release/net11.0/plane-fetch.dll'
        proc = subprocess.run([root/'tools/dotnet-prove',dll,'--corelib',core,'--report','json'],
                              capture_output=True,text=True,timeout=60)
        report = json.loads(proc.stdout)
        rows = [r for r in report['checks'] if r['signature'].startswith(('Proof::','Composition::'))]
        states = {r['method']:r['status'] for r in rows}
        methods = set(LEAVES) | {'ReaderDomain','ReaderStep','Publication','Oversize','FromContracts','StageExit','CompleteRelease',
                                 'DeniedPreserves','AllowedReplaces'}
        wanted = {k:'refuted' if k in expected else 'proved' for k in methods}
        if report['error'] or proc.returncode != int(bool(expected)) or len(rows)!=len(methods) or states != wanted:
            raise ValueError((name, [(r['method'],r['message']) for r in rows]))
        results[name] = dict(assembly=hashlib.sha256(dll.read_bytes()).hexdigest(),
                             stage=stage, flow=flow, checks=states, groups=aggregate(states),
                             witnesses=[r['message'] for r in rows if r['method'] in expected],
                             loopback=probe(work,sdk,dll,base,outcomes))
    return results


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Origin) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            runs = run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],f'http://127.0.0.1:{http.server_port}')
            print(json.dumps(dict(corelib=Path(sys.argv[3]).parent.name, runs=runs),indent=2))
        finally:
            http.shutdown()
