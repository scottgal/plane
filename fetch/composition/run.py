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
    'control': ('decision','DeniedPreserves','AllowedReplaces'),
    'content': ('WritePrefix','HashPrefix','PreservedUntilMove'),
    'fetchDecision': ('control','content')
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


DATA_CASES = {
    'emptyWrite': (('AsMemory(0, size)', 'AsMemory(0, 0)'), {'WritePrefix'},
                   ['published','digest-mismatch','oversize']),
    'emptyHash': (('AppendData(buffer, 0, size)', 'AppendData(buffer, 0, 0)'), {'HashPrefix'},
                  ['published','digest-mismatch','oversize']),
    'overwriteStage': (None, {'PreservedUntilMove'}, ['published','digest-mismatch','oversize'])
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
    if work.name in READER_CASES or work.name in ('emptyWrite', 'emptyHash'):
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
    elif work.name == 'overwriteStage':
        move = 'File.Move(stage, target, overwrite: true);'
        text = text.replace(move, 'File.WriteAllBytes(stage, new byte[result.Bytes]);\n        ' + move)
    caller = work/'Program.cs'
    caller.write_text(text.replace(call,call.replace('Download.CanPublish','Connection.Allow')))
    flow = extract(caller, 'flow')
    if flow['status'] != 'recognised':
        raise ValueError((work.name, flow))
    template = (HERE/'Composition.cs.txt').read_text()
    update = {'accumulate':'count + size', 'replace':'size'}[stage['update']]
    lengths = {'size':'size', 'zero':'0'}
    (work/'Composition.cs').write_text(template.replace('/*CALL*/', body)
        .replace('/*WRITE*/', lengths[stage['writeLength']])
        .replace('/*HASH*/', lengths[stage['hashLength']])
        .replace('/*FINAL*/', 'stagedByte' if flow['preserved'] else '0')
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
        response = json.loads(proc.stdout)
        status = response['status']
        data = target.read_bytes()
        published = status == 'published'
        replaced = data != b'previous'
        if replaced != (published or work.name == 'moveFirst'):
            raise ValueError((work.name, status, 'unexpected file effect'))
        expected_data = {'emptyWrite':b'', 'overwriteStage':bytes(len(OK))}.get(work.name, OK)
        if (status != expected[i] or proc.returncode != (0 if published else 1)
                or list(out.glob('*.part'))
                or (replaced and path == '/ok' and data != expected_data)
                or (replaced and path == '/large' and not (0 < len(data) <= 10485761 and not any(data)))):
            raise ValueError((work.name, path, status, len(data), proc.stderr))
        record = dict(status=status, targetBytes=len(data), replaced=replaced)
        if published and path == '/ok':
            record['digestMatchesTarget'] = response['digest'] == hashlib.sha256(data).hexdigest()
            if record['digestMatchesTarget'] != (work.name not in DATA_CASES):
                raise ValueError((work.name, response))
        results.append(record)
    if work.name == 'resetCounter' and results[-1]['targetBytes'] != 10485761:
        raise ValueError('Expected entire oversized payload')
    return results


def pinned(work, sdk, dll, base):
    payload = OriginWithPattern.payload
    expected = hashlib.sha256(payload).hexdigest()
    manifest = work/'pinned.json'
    manifest.write_text(json.dumps([dict(name='page',url=base+'/pattern',sha256=expected)]))
    out = work/'pinned'
    out.mkdir()
    target = out/'page'
    target.write_bytes(b'previous')
    proc = subprocess.run([sdk,dll,manifest,out],capture_output=True,text=True,timeout=45)
    response = json.loads(proc.stdout)
    data = target.read_bytes()
    published = work.name != 'emptyHash'
    want = {'emptyHash':b'previous', 'emptyWrite':b'', 'overwriteStage':bytes(len(payload))}.get(work.name, payload)
    if (data != want or proc.returncode != int(not published) or list(out.glob('*.part'))
            or response['status'] != ('published' if published else 'digest-mismatch')
            or (published and response['digest'] != expected)):
        raise ValueError((work.name, response, len(data)))
    return dict(status=response['status'], targetBytes=len(data), sourceDigest=expected,
                reportedDigest=response.get('digest'), targetDigest=hashlib.sha256(data).hexdigest())


class OriginWithPattern(Origin):
    payload = bytes(range(256)) * 65 + b'end'

    def do_GET(self):
        if self.path != '/pattern':
            return super().do_GET()
        self.send_response(200)
        self.send_header('Content-Length', str(len(self.payload)))
        self.end_headers()
        self.wfile.write(self.payload)


def build(work, sdk):
    subprocess.run([sdk,'build',work/'Fetch.csproj','-c','Release','-p:NativeClient=true',
                    '-p:PublishAot=false','-warnaserror','-v','quiet'],check=True,stdout=sys.stderr)
    dll = work/'bin/Release/net11.0/plane-fetch.dll'
    return dll


def verify(root, dll, core, expected):
    proc = subprocess.run([root/'tools/dotnet-prove',dll,'--corelib',core,'--report','json'],
                          capture_output=True,text=True,timeout=60)
    report = json.loads(proc.stdout)
    rows = [r for r in report['checks'] if r['signature'].startswith(('Proof::','Composition::'))]
    states = {r['method']:r['status'] for r in rows}
    methods = set(LEAVES) | {'ReaderDomain','ReaderStep','Publication','Oversize','FromContracts','StageExit','CompleteRelease',
                             'DeniedPreserves','AllowedReplaces',*GROUPS['content']}
    wanted = {k:'refuted' if k in expected else 'proved' for k in methods}
    if report['error'] or proc.returncode != int(bool(expected)) or len(rows)!=len(methods) or states != wanted:
        raise ValueError((dll, [(r['method'],r['message']) for r in rows]))
    return states, [r['message'] for r in rows if r['method'] in expected]


def run(root, sdk, core, base, replay=None):
    results = {}
    for name, (change, expected, outcomes) in {**CASES, **DATA_CASES, **FLOW_CASES, **READER_CASES}.items():
        work = root/name
        stage, flow = prepare(work, change)
        dll = build(work, sdk)
        if replay:
            prediction = replay.predict(dll, root/'tools/dotnet-prove')
        states, witnesses = verify(root, dll, core, expected)
        if replay:
            replay.compare(name, prediction, states, aggregate)
        results[name] = dict(assembly=hashlib.sha256(dll.read_bytes()).hexdigest(),
                             stage=stage, flow=flow, checks=states, groups=aggregate(states),
                             witnesses=witnesses,
                             loopback=probe(work,sdk,dll,base,outcomes))
        if name == 'original' or name in DATA_CASES:
            results[name]['pinned'] = pinned(work,sdk,dll,base)
    return results


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),OriginWithPattern) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            replay = None
            if sys.argv[4:] == ['--incremental']:
                from incremental import Replay
                replay = Replay(FETCH.parent/'bin/Release/net10.0/Plane.dll', Path(sys.argv[3]), GROUPS)
            elif sys.argv[4:]:
                raise SystemExit('Expected --incremental')
            runs = run(Path(sys.argv[1]),sys.argv[2],sys.argv[3],f'http://127.0.0.1:{http.server_port}', replay)
            output = replay.evidence() if replay else dict(corelib=Path(sys.argv[3]).parent.name, runs=runs)
            print(json.dumps(output,indent=2))
        finally:
            http.shutdown()
