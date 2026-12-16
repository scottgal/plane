"""Predict before execution, then let the actual sink challenge the prediction."""
import ast
import hashlib
import json
import runpy
import sys
import tempfile
import subprocess
from pathlib import Path
from callers import first, second, third, fourth, fifth, sixth, seventh, eighth
from publication import predict, select, compatible
from reader_effects import infer

def chunks(case):
    if case=='success':
        yield b'abc'
        yield b'def'
    elif case=='interrupted':
        yield b'abc'
        raise OSError('fixture')
    elif case=='rejected':
        block=bytes(8192)
        for _ in range(1280):
            yield block
        yield b'x'

def observe(fn,reader,event):
    visible=bytearray()
    try:
        status='success' if fn(reader,chunks(event),visible) else 'rejected'
    except OSError:
        status='interrupted'
    assert status==event
    if event=='success':
        assert visible==b'abcdef'
    return len(visible)

def check_http(read_checked):
    from fixture import HTTPServer, Response
    from threading import Thread
    from http.client import HTTPConnection
    limit=10*1024*1024
    with HTTPServer(('127.0.0.1',0),Response) as server:
        thread=Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for n in (0,limit,limit+1):
                client=HTTPConnection('127.0.0.1',server.server_port,timeout=10)
                try:
                    client.request('GET','/'+str(n))
                    response=client.getresponse()
                    assert response.status==200 and response.getheader('Content-Length') is None
                    visible=bytearray(b'prior')
                    accepted=read_checked(iter(lambda: response.read(4093),b''),visible)
                    assert accepted==(n<=limit)
                    assert visible==b'prior'+(b'x'*n if accepted else b'')
                finally:
                    client.close()
        finally:
            server.shutdown()
            thread.join()

def check_handoff(source):
    def inspect(path):
        return json.loads(subprocess.check_output(['dotnet','bin/Release/net10.0/Plane.dll',
                            'publication',path,'ReadContentWithLimitAsync']))
    handoff=inspect(source)
    assert handoff['status']=='recognised' and handoff['consumer']=='ProcessResponseAsync'
    text=source.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        file=Path(tmp)/source.name
        file.write_text(text.replace('memoryStream','stage42').replace('ProcessResponseAsync','NextStep'))
        assert inspect(file)==dict(handoff,consumer='NextStep')
        for before,after in [
            ('return memoryStream.ToArray();','var alias = memoryStream; return alias.ToArray();'),
            ('var memoryStream = new MemoryStream();','var memoryStream = new MemoryStream(new byte[32]);'),
            ('return await ProcessResponseAsync(content,','var alias = content; return await ProcessResponseAsync(alias,')]:
            assert text.count(before)==1
            file.write_text(text.replace(before,after))
            assert inspect(file)['status']=='unknown'
    return dict(handoff,sha256=hashlib.sha256(source.read_bytes()).hexdigest())

def main(folder,sourceFile):
    recipe=json.loads(Path(__file__).with_name('publication.recipe.json').read_text())
    assert recipe['reader']=='original.py'
    readerPath=folder/recipe['reader']
    summary=infer(readerPath.read_text())
    source=Path(__file__).with_name('callers.py').read_text()
    parsed=ast.parse(source)
    funcs=[first,second,third,fourth,fifth,sixth,seventh,eighth]
    predictions={fn.name:predict(fn,summary) for fn in parsed.body if isinstance(fn,ast.FunctionDef)}
    selected=compatible(parsed,summary,recipe)
    assert selected==['second','sixth']
    assert select(predictions,dict.fromkeys(recipe['publicBytes'],'visible'))==['first','fourth','fifth']
    reader=runpy.run_path(str(readerPath))['copy_checked']
    # Build only the shortest matching adapter with the same generated reader.
    choices=[n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name in selected]
    adapter=min((ast.get_source_segment(source,n) for n in choices),key=len)
    entry=ast.parse(adapter).body[0].name
    binding=f'def read_checked(chunks, output):\n    return {entry}(copy_checked, chunks, output)\n'
    solution=readerPath.read_text()+'\n'+adapter+'\n\n'+binding
    isolated={}
    exec(solution,isolated)
    (folder/'assembled.py').write_text(solution)
    assert [observe(lambda _,data,sink: isolated['read_checked'](data,sink),None,e)
            for e in ('success','rejected','interrupted')]==[6,0,0]
    check_http(isolated['read_checked'])
    # Renaming locals cannot change an alias relationship.
    renamed=ast.parse(source.replace('pending','temp42').replace('output','dest7'))
    assert predictions=={fn.name:predict(fn,summary) for fn in renamed.body if isinstance(fn,ast.FunctionDef)}
    report={'handoff':check_handoff(sourceFile),'selected':selected,'assembled':entry,
            'solutionSha256':hashlib.sha256(solution.encode()).hexdigest(),
            'recipe':recipe,
            'readerSha256':hashlib.sha256(readerPath.read_bytes()).hexdigest(),
            'callersSha256':hashlib.sha256(source.encode()).hexdigest(),'cases':{}}
    for fn in funcs:
        prediction=predictions[fn.__name__]
        counts={event:observe(fn,reader,event) for event in ['success','rejected','interrupted']}
        for event,n in counts.items():
            if fn==eighth:
                assert prediction[event]=='unknown'
            else:
                assert prediction[event]==('visible' if n else 'withheld'),(fn,event,n,prediction)
        report['cases'][fn.__name__]=dict(predicted=prediction,observedBytes=counts)
        print(fn.__name__,counts,prediction)
    (folder/'publication.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]),Path(sys.argv[2]))
