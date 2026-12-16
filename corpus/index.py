"""Searchable, local-only candidate inventory from pinned default branches."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import tempfile

os.umask(0o077)
ROOT = Path.home() / '.plane'
DB = ROOT / 'corpus.sqlite'
DLL = Path(__file__).resolve().parents[1] / 'bin/Release/net10.0/Plane.dll'
CODE = set('cs py js jsx ts tsx rb java rs fs fsx go kt c cpp h hpp vb sh ps1 sql swift razor cshtml axaml xaml html css scss vue svelte graphql php lua scala r pl'.split())


def terms(text):
    return ' '.join(re.findall('[a-zA-Z0-9]+', re.sub(r'(?<=[a-z0-9])(?=[A-Z])', ' ', text)))


def python_items(data):
    try:
        module = ast.parse(data)
    except (SyntaxError, ValueError, UnicodeError, RecursionError):
        return [], True
    items = []
    for fn in ast.walk(module):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        calls = sorted({getattr(n.func, 'attr', getattr(n.func, 'id', ''))
                        for n in ast.walk(fn) if isinstance(n, ast.Call)})
        checks = [c for c in calls if c.startswith('assert')]
        if any(isinstance(n, ast.Assert) for n in ast.walk(fn)):
            checks.append('assert')
        kind = 'test' if fn.name.startswith('test_') else 'function'
        items.append((kind, fn.name, fn.lineno, ' '.join(calls), ' '.join(checks)))
    return items, False


def scan(db, repo, roslyn):
    git = ['git', '-C', repo['path']]
    tree = subprocess.check_output(git + ['ls-tree', '-rlz', repo['oid']])
    with subprocess.Popen(git + ['cat-file', '--batch'], stdin=-1, stdout=-1) as blobs:
        for row in tree.split(b'\0'):
            if not row:
                continue
            header, raw = row.split(b'\t', 1)
            mode, kind, oid, size = header.decode().split()
            path = raw.decode(errors='replace')
            ext = Path(path).suffix.lower()[1:]
            state = 'path'
            items = []
            words = ''
            if mode in ('100644','100755') and ext in CODE:
                state = 'large'
                if int(size) <= 2_000_000:
                    blobs.stdin.write(oid.encode()+b'\n')
                    blobs.stdin.flush()
                    reply = blobs.stdout.readline().split()
                    if reply != [oid.encode(), b'blob', size.encode()]:
                        raise ValueError('Git object mismatch')
                    data = blobs.stdout.read(int(size))
                    if blobs.stdout.read(1) != b'\n':
                        raise ValueError('truncated Git stream')
                    partial = False
                    if data.startswith(b'version https://git-lfs.github.com/spec/'):
                        state = 'lfs'
                    else:
                        if ext == 'cs':
                            roslyn.stdin.write(base64.b64encode(data)+b'\n')
                            roslyn.stdin.flush()
                            result = json.loads(roslyn.stdout.readline())
                            items, partial = result['items'], result['partial']
                        elif ext == 'py':
                            items, partial = python_items(data)
                        state = 'partial' if partial else 'indexed'
                        words = ' '.join(dict.fromkeys(re.findall(r'[A-Za-z][A-Za-z0-9_]{2,64}',data.decode(errors='ignore'))))
            fid = db.execute('insert into files(repo,path,oid,state) values(?,?,?,?)',
                             (repo['name'],path,oid,state)).lastrowid
            def docs():
                yield (fid, 'file', 1, path, terms(path), terms(words), '')
                for kind, name, line, calls, checks in items:
                    yield (fid, kind, line, name, terms(name), terms(calls), terms(checks))
            db.executemany('insert into docs values(?,?,?,?,?,?,?)',docs())
        blobs.stdin.close()
        if blobs.wait():
            raise RuntimeError('git cat-file failed')


def build():
    snap = json.loads((ROOT / 'snapshot.json').read_text())
    if len(snap['repos']) != snap['total'] or any(r['status'] == 'failed' for r in snap['repos']):
        raise ValueError('incomplete snapshot')
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        dest = Path(tmp) / DB.name
        db = sqlite3.connect(dest)
        db.executescript("""
            create table repos(name primary key, revision, private, fork, status);
            create table files(id integer primary key, repo, path, oid, state);
            create virtual table docs using fts5(fid unindexed,kind unindexed,line unindexed,
                symbol unindexed,title,calls,checks);
        """)
        with subprocess.Popen(['dotnet',DLL,'corpus'],stdin=-1,stdout=-1) as roslyn:
            for r in snap['repos']:
                db.execute('insert into repos values(?,?,?,?,?)',
                           (r['name'],r.get('oid'),r['private'],r['fork'],r['status']))
                if r['status']=='ready':
                    scan(db,r,roslyn)
                print(r['name'],r['status'],flush=True)
            roslyn.stdin.close()
            if roslyn.wait():
                raise RuntimeError('Roslyn failed')
        db.execute("insert into docs(docs) values('integrity-check')")
        db.commit()
        db.close()
        dest.replace(DB)


def search(query, kind, repo, count):
    tokens = terms(query).split()
    if not tokens:
        raise ValueError('empty query')
    db = sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)
    rows = db.execute("""select f.repo,r.revision,f.path,d.line,d.kind,d.symbol,d.checks
        from docs d join files f on f.id=d.fid join repos r on r.name=f.repo
        where docs match ? and (?='all' or d.kind=?) and (? is null or f.repo=? collate nocase)
        order by bm25(docs,0,0,0,0,5,1,2),f.repo,f.path,d.line limit ?""",
        (' AND '.join('"'+t+'"' for t in tokens),kind,kind,repo,repo,count))
    for name,sha,path,line,typ,symbol,checks in rows:
        print(f'{name}@{sha[:10]} {path}:{line} [{typ}] {symbol} {checks}'.rstrip())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('query',nargs='?')
    parser.add_argument('--kind',choices=['file','method','function','test','all'],default='test')
    parser.add_argument('--repo')
    parser.add_argument('--count',type=int,default=8)
    args = parser.parse_args()
    if args.query:
        search(args.query,args.kind,args.repo,args.count)
    else:
        build()
