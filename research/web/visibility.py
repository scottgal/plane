"""One reader, two publication policies. Observe the sink after failure."""
import hashlib, json, runpy, sys
from pathlib import Path

def exercise(reader, staged, fault):
    visible = bytearray()
    sink = bytearray() if staged else visible
    def payload():
        if fault=='interrupted':
            yield b'abc'
            raise OSError('fixture interrupted')
        if fault=='oversize':
            for _ in range(1280):
                yield bytes(8192)
            yield b'x'
        else:
            yield b'abc'
            yield b'def'
    try:
        if not reader(payload(),sink.extend):
            status='rejected'
        else:
            if staged:
                visible.extend(sink)
            status='ok'
    except OSError:
        status='read error'
    if status=='ok' and visible!=b'abcdef':
        raise AssertionError('incomplete success')
    return status,len(visible)

def main(folder):
    source=folder/'original.py'
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    reader=runpy.run_path(str(source))['copy_checked']
    evidence=dict(readerSha256=digest,compositions={})
    for mode in ('direct','staged'):
        staged=mode=='staged'
        results={}
        for fault,status,count in [('none','ok',6),('interrupted','read error',3),('oversize','rejected',10485760)]:
            observed=exercise(reader,staged,fault)
            expected=status,0 if staged and status!='ok' else count
            if observed!=expected:
                raise AssertionError((mode,fault,expected,observed))
            results[fault]=dict(outcome=observed[0],publicBytes=observed[1])
        evidence['compositions'][mode]=results
        print(mode,results)
    (folder/'visibility.json').write_text(json.dumps(evidence,indent=2)+'\n')

if __name__=='__main__':
    main(Path(sys.argv[1]))
