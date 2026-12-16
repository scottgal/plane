"""Compare indexed paths and revisions with all pinned trees, then exercise retrieval."""
import json
import base64
import sqlite3
import subprocess

from index import DB, ROOT, DLL, python_items

if not __debug__:
    raise SystemExit('run without -O')
db = sqlite3.connect(DB.as_uri() + '?mode=ro', uri=True)
snapshot = json.loads((ROOT / 'snapshot.json').read_text())
assert db.execute('pragma integrity_check').fetchone() == ('ok',)
assert db.execute('select count(*) from repos').fetchone()[0] == snapshot['total']
for r in snapshot['repos']:
    assert db.execute('select revision,status from repos where name=?', (r['name'],)).fetchone() == (
        r.get('oid'), r['status'])
    if r['status'] == 'empty':
        continue
    raw = subprocess.check_output(['git','-C',r['path'],'ls-tree','-rz',r['oid']])
    entries = [line.split(b'\t',1) for line in raw.split(b'\0') if line]
    expected = sorted((path.decode(errors='replace'), head.split()[2].decode()) for head,path in entries)
    actual = db.execute('select path,oid from files where repo=? order by path,oid',(r['name'],)).fetchall()
    assert actual == expected, r['name']
assert db.execute("select id from files order by id").fetchall() == db.execute(
    "select fid from docs where kind='file' order by fid").fetchall()
assert python_items(b'def test_copy():\n    assert copy(data)\n')[0][0][3:] == ('copy','assert')
test = b'class C { [Fact] void CopyTest() { Assert.True(Read()); } }'

card = json.loads(subprocess.check_output(['dotnet',DLL,'corpus'],input=base64.b64encode(test)+b'\n'))
assert card['items'] == [['test','C.CopyTest',1,'True Read','True']]
for query in ['select status,count(*) from repos group by status',
              'select state,count(*),count(distinct repo) from files group by state',
              '''select kind,count(*),count(distinct repo),sum(checks!='') from docs d
                 join files f on f.id=d.fid group by kind''']:
    print(db.execute(query).fetchall())
