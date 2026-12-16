"""Compare a cumulative reader with a disposable last-chunk-only control."""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path
from prove import prove
from fixture import Response, HTTPServer
from http.client import HTTPConnection
from threading import Thread
from derive import identity, normalise, read

METHOD='ReadContentWithLimitAsync'
UPDATE='totalRead += bytesRead;'
LIMIT=10485760

def inspect(path):
    return json.loads(subprocess.check_output(['dotnet','bin/Release/net10.0/Plane.dll',
                                               'stream',path,METHOD]))

def qualify(rule):
    if rule['status']!='recognised':
        return 'unknown'
    c=rule['contract']
    if c['update']=='replace' and c['maxChunk']<=c['rejectAbove']:
        return 'contradicted'
    if c['update']=='accumulate' and c['rejectAbove']==LIMIT:
        return 'supported'
    return 'unknown'

def generate(rule):
    c=rule['contract']
    update={'accumulate':'count + size','replace':'size'}[c['update']]
    return f'''def copy_checked(chunks, write):
    count = {c["initial"]}
    for chunk in chunks:
        size = len(chunk)
        if not 0 < size <= {c["maxChunk"]}:
            raise ValueError("outside read domain")
        count = {update}
        if count > {c["rejectAbove"]}:
            return False
        write(chunk)
    return True
'''

def python_replay(policy,size,pattern):
    # Count bytes delivered to the sink, including on failure.
    writes=[]
    def chunks():
        nonlocal size
        block=bytes(8192)
        while size:
            n=min(size,pattern[len(writes)%len(pattern)])
            yield block[:n]
            size-=n
    accepted=policy(chunks(),lambda block:writes.append(len(block)))
    return 'accept' if accepted else 'reject',sum(writes),len(writes)

def loopback(policy):
    # The sink is private until success, as in WebFetcher. A public sink would leak
    # the already-written prefix on late rejection.
    with HTTPServer(('127.0.0.1',0),Response) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for size in (LIMIT,LIMIT+1):
                client=HTTPConnection('127.0.0.1',server.server_port,timeout=10)
                try:
                    client.request('GET','/'+str(size))
                    response=client.getresponse()
                    assert response.status==200 and response.getheader('Content-Length') is None
                    staged=bytearray()
                    accepted=policy(iter(lambda: response.read(4093),b''),staged.extend)
                    published=bytes(staged) if accepted else None
                    if size==LIMIT:
                        assert published==b'x'*size
                    else:
                        assert published is None and 0<len(staged)<size
                finally:
                    client.close()
        finally:
            server.shutdown()
            thread.join()

def compiled(work):
    log=subprocess.check_output(['dotnet','run','--no-restore','--project',work/'replay','-c','Release'],text=True)
    assert "interrupted after three bytes, no result" in log
    rows={}
    for line in log.splitlines():
        if line.startswith('chunk '):
            _,size,pattern,reads,outcome=line.split()
            rows[int(size),tuple(map(int,pattern.split(',')))]=(int(reads),outcome)
    assert len(rows)==12
    return rows

def run(work):
    # Only web/run.sh's temporary git archive may be changed.
    source=work/'src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs'
    text=source.read_text()
    assert text.count(UPDATE)==1
    original=inspect(source)
    base=normalise(read(source,METHOD,'totalRead'))
    # A different recipe must expose a counterexample even for the original reader.
    assert prove(original['contract'],LIMIT-1)[1]==['sat','sat']
    temp=work/'control.cs'
    for replacement,expected in [
        ('totalRead = totalRead + bytesRead;', 'supported'),
        ('totalRead = bytesRead;', 'contradicted'),
        ('totalRead += Math.Abs(bytesRead);', 'unknown'),
        ('totalRead += bytesRead + 1;', 'unknown'),
        ('if (bytesRead > 1) totalRead += bytesRead;', 'unknown'),
        ('await memoryStream.WriteAsync(buffer.AsMemory(0, bytesRead)); '+UPDATE,'unknown')]:
        temp.write_text(text.replace(UPDATE,replacement))
        rule=inspect(temp)
        assert qualify(rule)==expected,(replacement,rule)
        if expected=='supported':
            assert rule['contract']==original['contract']
        if expected=='unknown':
            assert 'contract' not in rule
    temp.write_text(text.replace('totalRead','n').replace('bytesRead','k').replace('buffer','payloadBuffer'))
    assert inspect(temp)['contract']==original['contract']
    shutil.copy('web/Chunks.cs.txt',work/'replay/Program.cs')
    out=work/'state'
    out.mkdir(exist_ok=True)
    report={}
    for mode,body in [('original',text),('control',text.replace(UPDATE,'totalRead = bytesRead;'))]:
        source.write_text(body)
        try:
            rule=inspect(source)
            assert qualify(rule)==('supported' if mode=='original' else 'contradicted')
            assert normalise(read(source,METHOD,'totalRead'))==base
            smt,answers=prove(rule['contract'],LIMIT)
            assert answers==(['unsat','unsat'] if mode=='original' else ['sat','sat'])
            (out/(mode+'.smt2')).write_text(smt)
            code=generate(rule)
            ns={}
            exec(code,ns)
            (out/(mode+'.py')).write_text(code)
            if mode=='original':
                loopback(ns['copy_checked'])
            rows=compiled(work)
            evidence=[]
            for (size,pattern),(reads,actual) in rows.items():
                outcome,written,n=python_replay(ns['copy_checked'],size,pattern)
                expected='reject' if mode=='original' and size>LIMIT else 'accept'
                assert actual==outcome==expected,(size,pattern,actual,outcome)
                assert reads==n+int(outcome=='reject')
                assert written==size if outcome=='accept' else written<=LIMIT
                if size>LIMIT:
                    evidence.append(dict(chunking=pattern,reads=reads,outcome=outcome,pythonBytesWritten=written))
            report[mode]=dict(rule=rule,id=identity(rule['contract']),sha256=hashlib.sha256(body.encode()).hexdigest(),
                              solver=answers,oversized=evidence)
        finally:
            source.write_text(text)
    assert report['original']['id']!=report['control']['id']
    (out/'trace.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: loopback with staged output, Z3 transition checks, 24 C#/Python replays, identical scalar guards, distinct state contracts')
    for key,row in report.items():
        print(key,row['oversized'])

if __name__=='__main__':
    if not __debug__:
        sys.exit('Run without -O')
    directory=Path(sys.argv[1]).resolve()
    if not (directory/'source.tar').is_file() or (directory/'.git').exists():
        sys.exit('Expected the isolated archive created by web/run.sh')
    run(directory)
