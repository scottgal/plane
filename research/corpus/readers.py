"""Compare lexical reader hits with Plane's narrower structural recogniser."""
import json
import sqlite3
import subprocess
import tempfile
from pathlib import Path

from index import DB, ROOT, DLL

snapshot = json.loads((ROOT / 'snapshot.json').read_text())
locations = {(r['name'],r.get('oid')):r.get('path') for r in snapshot['repos']}
db = sqlite3.connect(DB.as_uri()+'?mode=ro', uri=True)
rows = db.execute("""select f.repo,r.revision,f.path,f.oid,d.line,d.symbol from docs d
    join files f on f.id=d.fid join repos r on r.name=f.repo
    where docs match 'calls:(read async to array write) AND title:limit'
    and d.kind='method' order by f.repo,f.path,d.line""")
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/'Reader.cs'
    for repo,revision,file,oid,line,symbol in rows:
        location = locations[repo,revision]
        path.write_bytes(subprocess.check_output(['git','-C',location,'cat-file','blob',oid]))
        candidate = subprocess.run(['dotnet',DLL,'stream',path,symbol.split('.')[-1]],
                                   capture_output=True,text=True)
        result = json.loads(candidate.stdout) if candidate.returncode == 0 else dict(status='analysis error')
        print(json.dumps(dict(repo=repo,revision=revision,path=file,blob=oid,line=line,
                              symbol=symbol,result=result)))
