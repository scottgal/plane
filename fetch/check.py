"""Exercise the real CLI against a loopback origin, including failures mid-stream."""
import hashlib
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import json
import sys
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Thread

LIMIT = 10 * 1024 * 1024
OK = b'plane\x00fetch'
SEEN = []


class Origin(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        tag = self.headers.get('If-None-Match')
        SEEN.append((self.path, tag))
        if self.path == '/ok' and tag == '"v1"':
            self.send_response(304)
            self.end_headers()
            return
        if self.path == '/large':
            self.send_response(200)
            self.send_header('Transfer-Encoding','chunked')
            self.end_headers()
            for size in (LIMIT, 1):
                self.wfile.write(f'{size:x}\r\n'.encode() + bytes(size) + b'\r\n')
            self.wfile.write(b'0\r\n\r\n')
            return
        data = {'/empty':b'', '/limit':bytes(LIMIT)}.get(self.path, OK)
        self.send_response({'/error':503,'/unexpected':304,'/partial':206}.get(self.path,200))
        length = {'/broken':50, '/huge':LIMIT+1}.get(self.path,len(data))
        self.send_header('Content-Length',str(length))
        self.send_header('ETag','"v1"')
        self.end_headers()
        self.wfile.write(data)


def run(*jobs, code=0):
    manifest.write_text(json.dumps([dict(name=name,url=base+url,sha256=digest)
                                    for name,url,digest in jobs]))
    result = subprocess.run([*command,manifest,out],capture_output=True,text=True,timeout=45)
    assert result.returncode == code, (result.stdout,result.stderr)
    assert not list(out.glob('*.part'))
    return [json.loads(line)['status'] for line in result.stdout.splitlines()]


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('run without -O')
    dll = Path(__file__).parent/'bin/Release/net10.0/plane-fetch.dll'
    command = sys.argv[1:] or ['dotnet',dll]
    with TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1',0),Origin) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        base = f'http://127.0.0.1:{http.server_port}'
        manifest = Path(tmp)/'manifest.json'
        out = Path(tmp)/'out'
        path = out/'page'
        job = ('page','/ok',hashlib.sha256(OK).hexdigest())
        assert run(job) == ['published'] and path.read_bytes() == OK
        assert run(job) == ['unchanged'] and SEEN[-1][1] == '"v1"'
        path.write_bytes(b'bad cache')
        assert run(job) == ['published'] and SEEN[-1][1] is None
        assert run(('page','/ok','0'*64), code=1) == ['digest-mismatch']
        for url, status in [('/huge','oversize'),('/large','oversize'),('/error','http-503'),
                            ('/unexpected','http-304'),('/partial','http-206'),('/broken','io-error')]:
            assert run(('page',url,None),code=1) == [status]
            assert path.read_bytes() == OK and SEEN[-1][1] is None
        assert run(('a','/error',None), ('b','/limit',None), ('c','/empty',None),code=1) == [
            'http-503','published','published']
        assert (out/'b').stat().st_size == LIMIT and (out/'c').read_bytes() == b''
        count = len(SEEN)
        run(job, job, code=2)
        run(('bad name','/ok',None),code=2)
        run(('not-hex','/ok','z'*64),code=2)
        run(('','/ok',None),code=2)
        manifest.write_text('[{"name":"a","url":"http://localhost/","typo":true}]')
        assert subprocess.run([*command,manifest,out],capture_output=True,timeout=10).returncode == 2
        run(('../escape','/ok',None),code=2)
        assert len(SEEN)==count
        http.shutdown()
        print('PASS: batch, bounds, publication, ETags, integrity, interrupted reads and manifest validation')
