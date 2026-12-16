"""Index trusted local solutions once. Score recipe variations without executing them."""
import argparse
import ast
from copy import deepcopy
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from evidence import GROUPS, environment, pending, stamps, digest
from measure import load, measure

from reader_effects import infer
from retrieve import lookup

HERE = Path(__file__).parent
LIMIT = 10 * 1024 * 1024


def refresh(path, previous, env):
    if not __debug__:
        raise RuntimeError('run without -O')
    source = path.read_bytes()
    revision = digest(source)
    current = stamps(revision, env)
    todo = pending(previous, current)
    facts = {}
    entry = None
    for group, keys in GROUPS.items():
        if group not in todo:
            facts.update({key: previous['facts'][key] for key in keys})
            continue
        if group == 'shape':
            text = source.decode()
            fn, = [n for n in ast.parse(text).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'copy_checked']
            original = ast.get_source_segment(text, fn)
            summary = infer(original)
            assert summary and summary.max_chunk == 8192 and 0 < summary.limit <= LIMIT
            values = digest(original.encode()), summary.limit, summary.max_chunk
        else:
            if entry is None:
                entry = load(source)
            values = measure(entry, group, facts['limit'], env)
        assert len(keys) == len(values)
        facts.update(zip(keys, values))
    return dict(hash=revision, facts=facts, stamps=current), todo


def index(path):
    return refresh(path, {}, environment())[0]


def main(folder, incremental=False):
    recipe=json.loads((HERE/'publication.recipe.json').read_text())
    files=['assembled.py','origin_site.py','origin_boundary.py','bridged.py']
    catalogue = folder / 'catalogue.json'
    previous = json.loads(catalogue.read_text()) if incremental and catalogue.exists() else {}
    records = {}
    env = environment()
    for name in files:
        path = folder / name
        if path.is_symlink():
            raise ValueError('unexpected fixture symlink')
        records[name], rerun = refresh(path, previous.get(name, {}), env)
        print(name, 'rerun', rerun)
    if incremental:
        catalogue.write_text(json.dumps(records, indent=2) + '\n')
        return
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--refresh', action='store_true', help='only rerun stale fixture checks')
    args = parser.parse_args()
    main(args.folder, args.refresh)
