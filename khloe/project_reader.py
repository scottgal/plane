"""Reproduce from the reviewed LucidView blob, without building the repository."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import sys

root = Path.home()/'.plane'
repo = next(r for r in json.loads((root/'snapshot.json').read_text())['repos'] if r['name']=='lucidview')
blob = '7b11b7f21e971d3a8fdf193a13a27a68fce3be32'
source = subprocess.check_output(['git','-C',repo['path'],'cat-file','blob',blob])
if hashlib.sha256(source).hexdigest() != '63cc80c8a79fd82af6b885e1c91818cf27d8c83749abfca01d3a0c20d70e7b2e':
    raise ValueError('unexpected source')
if sys.argv[1:] == ['original']:
    # Reviewed lines 888-904 of the pinned file only.
    print('static class Original {')
    print('\n'.join(source.decode().splitlines()[887:904]).replace('private static', 'public static', 1))
    print('}')
    sys.exit(0)
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp)/'MainWindow.FileOperations.cs'
    file.write_bytes(source)
    subprocess.run(['dotnet','run','--no-build','--project','khloe','--','specialise',
                    file,'ReadBodyWithLimitAsync'],check=True)
