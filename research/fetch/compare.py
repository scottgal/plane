"""Measure a fresh process fetching one loopback document with no prior cache."""
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from check import OK, Origin, ThreadingHTTPServer

sdk, managed, native = sys.argv[1:]
with tempfile.TemporaryDirectory() as work, ThreadingHTTPServer(('127.0.0.1',0),Origin) as http:
    threading.Thread(target=http.serve_forever, daemon=True).start()
    root = Path(work)
    # Run the binary alone, away from the SDK output tree and debug symbols.
    exe = shutil.copy2(native, root)
    manifest = root/'batch.json'
    manifest.write_text(json.dumps([dict(name='page',url=f'http://127.0.0.1:{http.server_port}/ok')]))
    commands = [('managed', [sdk, managed]), ('native', [exe])]
    samples = {name:[] for name,_ in commands}
    expected = dict(name='page',status='published',digest=hashlib.sha256(OK).hexdigest())
    for i in range(11):
        for name,command in (commands if i % 2 else reversed(commands)):
            out = root/f'{i}-{name}'
            start = time.perf_counter_ns()
            result = subprocess.run([*command,manifest,out],check=True,capture_output=True,timeout=45)
            elapsed = (time.perf_counter_ns()-start)/1e6
            if json.loads(result.stdout) != expected or (out/'page').read_bytes() != OK:
                raise RuntimeError(f'{name} failed parity check')
            if i:
                samples[name].append(round(elapsed,2))
    http.shutdown()
    print(json.dumps(dict(nativeSha256=hashlib.sha256(Path(exe).read_bytes()).hexdigest(),
                          elapsedMs=samples, medianMs={k:statistics.median(v) for k,v in samples.items()})))
