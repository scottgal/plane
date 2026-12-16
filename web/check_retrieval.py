"""Index trusted local solutions once. Score recipe variations without executing them."""
import ast
from copy import deepcopy
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from check_origin import load, body, LIMIT
from reader_effects import infer
from retrieve import lookup, digest

HERE=Path(__file__).parent


def probe(reader,size,error=None):
    output=bytearray()
    try:
        result=reader(body(size,error),output)
        assert type(result) is bool
        signal='return '+str(result)
    except (OSError,ValueError) as exc:
        signal='raise '+type(exc).__name__
        identity=exc is error
    else:
        identity=False
    if signal=='return True':
        assert output==bytes(size)
    return signal, 'visible' if output else 'withheld', identity


def index(path):
    source=path.read_text()
    fn,=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='copy_checked']
    original=ast.get_source_segment(source,fn)
    summary=infer(original)
    assert summary and summary.max_chunk==8192 and 0<summary.limit<=LIMIT
    entry=load(source)
    facts={'readerSha256':digest(original.encode()),'limit':summary.limit,'maxChunk':summary.max_chunk}
    for name,size,fault in [('success',summary.limit,None),('rejected',summary.limit+1,None),
                            ('interrupted',3,OSError('limit'))]:
        signal,visibility,_=probe(entry,size,fault)
        facts[name+'.signal']=signal
        facts[name+'.bytes']=visibility
    for kind in (OSError,ValueError):
        _,visibility,identity=probe(entry,3,kind('limit'))
        facts[kind.__name__+'.identity']=identity
        facts[kind.__name__+'.bytes']=visibility
    return dict(hash=digest(path.read_bytes()),facts=facts)


def main(folder):
    recipe=json.loads((HERE/'publication.recipe.json').read_text())
    files=['assembled.py','origin_site.py','origin_boundary.py','bridged.py']
    records={name:index(folder/name) for name in files}
    report={}
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        for name in files:
            shutil.copy(folder/name,root)
        base=(root/'assembled.py').read_text()
        (root/'strict.py').write_text(base.replace('count > ','count >= '))
        (root/'direct.py').write_text(base.replace('return second(copy_checked, chunks, output)',
                                                   'return copy_checked(chunks, output.extend)'))
        pool=deepcopy(records)
        for name in ('strict.py','direct.py'):
            pool[name]=index(root/name)
        def exercise(key,request,expected):
            result=lookup(root,request,pool)
            assert result['selected']==expected,(key,result)
            print(key,expected)
            report[key]=result
        exercise('base',recipe,'assembled.py')
        domain=recipe['domain']
        exercise('oneByteLess',dict(recipe,domain=dict(domain,limit=LIMIT-1)),'strict.py')
        exercise('largerChunks',dict(recipe,domain=dict(domain,maxChunk=16384)),None)
        exercise('directOutput',dict(recipe,publicBytes=dict.fromkeys(recipe['publicBytes'],'visible')),'direct.py')
        pin=records['origin_boundary.py']['facts']['readerSha256']
        exercise('preserveReader',dict(recipe,requireReaderSha256=pin),'origin_boundary.py')
        wide=dict(recipe,domain=dict(domain,iteratorErrors=['OSError','ValueError']))
        exercise('extraError',wide,'assembled.py')
        assert 'bridged.py' in report['base']['eligible'] and 'bridged.py' not in report['extraError']['eligible']
        (root/'origin_boundary.py').write_text('raise RuntimeError("must never run")')
        exercise('stalePinnedReader',dict(recipe,requireReaderSha256=pin),None)
        assert report['stalePinnedReader']['reasons']['origin_boundary.py']==['source drift']
        del pool['assembled.py']['facts']['rejected.signal']
        exercise('missingEvidence',recipe,'origin_site.py')
        assert report['missingEvidence']['reasons']['assembled.py']==['rejected.signal: unknown']
    # Temporary variants and deliberately damaged records never enter the real index.
    (folder/'catalogue.json').write_text(json.dumps(records,indent=2)+'\n')
    (folder/'retrieval.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]))
