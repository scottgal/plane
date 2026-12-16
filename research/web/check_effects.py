"""Cross the same caller programs with three different reader exit policies."""
import ast
import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
import callers
from bridge import bridge
from publication import compatible, predict, select, trace
from reader_effects import infer

HERE=Path(__file__).parent


def payload(event):
    if event=='empty':
        return
    if event=='success':
        yield b'abc'
        yield b'def'
    elif event=='rejected':
        block=bytes(8192)
        for _ in range(1280):
            yield block
        yield b'x'
    else:
        if event=='interrupted':
            yield b'abc'
        raise OSError('fixture')


def replay(fn,reader,event):
    output=bytearray()
    try:
        result=fn(reader,payload(event),output)
        assert type(result) is bool
        signal='return '+str(result)
    except (OSError,ValueError) as error:
        signal='raise '+type(error).__name__
    if event=='success':
        assert output==b'abcdef'
    return ('visible' if output else 'withheld',signal),len(output)


def check_unknown(base,module,recipe):
    for old,new in [
        ('count = count + size','count = size'),
        ('return False','return choose_policy()'),
        ('return False','raise LookupError("unsupported")'),
        ('write(chunk)','callback(chunk)'),
        ('size = len(chunk)','size = len(chunk) + 1'),
        ('count = 0','count = 1'),
        ('10485760','1'),
        ('return False','write(chunk); return False')]:
        assert old in base
        summary=infer(base.replace(old,new))
        assert summary is None and compatible(module,summary,recipe)==[]


def main(folder):
    base=(folder/'original.py').read_text()
    recipe=json.loads((HERE/'publication.recipe.json').read_text())
    source=(HERE/'callers.py').read_text()
    module=ast.parse(source)
    fns=[fn for fn in module.body if isinstance(fn,ast.FunctionDef)]
    assert len(fns)==8 and base.count('return False')==1
    check_unknown(base,module,recipe)
    assert infer(base)==infer(base.replace('count','n').replace('write','emit')
                              .replace('size','length').replace('n = n + length','n += length'))
    assert infer(base)==infer(base.replace('> 10485760','>= 10485761'))
    wider=dict(recipe,domain=dict(recipe['domain'],iteratorErrors=['OSError','ValueError']))
    assert not compatible(module,infer(base.replace('10485760','10485761')),recipe)
    report={'callersSha256':hashlib.sha256(source.encode()).hexdigest(),'readers':{}}
    known=unknown=0
    for kind,statement in [('boolean','return False'),('distinct','raise ValueError("limit")'),
                           ('shared','raise OSError("limit")')]:
        code=base.replace('return False',statement)
        summary=infer(code)
        assert summary is not None
        effects=summary.events()
        predicted={fn.name:{key:trace(fn,e) for key,e in effects.items()} for fn in fns}
        visible=select({fn.name:predict(fn,summary) for fn in fns},recipe['publicBytes'])
        eligible=compatible(module,summary,recipe)
        assert visible==(['second','sixth'] if kind=='boolean' else ['second','third','sixth'])
        assert eligible==(['second','sixth'] if kind=='boolean' else [])
        fixes=bridge(module,summary,recipe)
        assert set(fixes)==(set(visible) if kind=='distinct' else set())
        # Behaviour and labels are frozen above before executing these trusted fixtures.
        env={}
        exec(code,env)
        observations={}
        for fn in fns:
            rows={}
            for event in effects:
                actual,size=replay(getattr(callers,fn.name),env['copy_checked'],event)
                expected=predicted[fn.name][event]
                if fn.name=='eighth':
                    assert expected==('unknown','unknown')
                    unknown+=1
                else:
                    assert actual==expected,(fn.name,kind,event,expected,actual)
                    known+=1
                rows[event]=size
            observations[fn.name]=rows
        if fixes:
            assert not bridge(module,summary,wider)
            for name,adapter in fixes.items():
                isolated={}
                exec(adapter,isolated)
                for event,expected in {
                    'success':(('visible','return True'),6),
                    'rejected':(('withheld','return False'),0),
                    'interrupted':(('withheld','raise OSError'),0),
                    'empty':(('withheld','return True'),0),
                    'early_interrupt':(('withheld','raise OSError'),0)
                }.items():
                    assert replay(isolated[name],env['copy_checked'],event)==expected
            chosen=min(fixes,key=lambda name:len(fixes[name]))
            solution=code+'\n'+fixes[chosen]+'\n\ndef read_checked(chunks, output):\n    return '+chosen+'(copy_checked, chunks, output)\n'
            (folder/'bridged.py').write_text(solution)
            isolated={}
            exec(solution,isolated)
            from check_publication import check_http
            check_http(isolated['read_checked'])
            # Outside the declared domain this handler swallows an unrelated error.
            def invalid_source():
                yield b'abc'
                raise ValueError('malformed input')
            output=bytearray()
            assert isolated['read_checked'](invalid_source(),output) is False and not output
            report['counterexample']={'cause':'iterator raised ValueError after a valid chunk',
                'observed':'returned False instead of propagating error','eligibleWithWiderDomain':False}
        report['readers'][kind]=dict(statement=statement,readerSha256=hashlib.sha256(code.encode()).hexdigest(),
            summary=asdict(summary),events={k:asdict(v) for k,v in effects.items()},
            publicationOnly=visible,compatible=eligible,bridged=list(fixes),observedBytes=observations)
        print(kind, 'publication only', visible, 'with signal contract',eligible)
    assert (known,unknown)==(105,15)
    report.update(matched=known,unknown=unknown)
    (folder/'effects.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS:',known,'matching visibility and signal pairs,',unknown,'unknown')


if __name__=='__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]))
