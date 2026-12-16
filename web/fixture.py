"""Loopback only. The adapter is hand-written, the byte policy is generated."""
import json, sys, threading, http.client, runpy
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

class Response(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        self.send_response(200)
        self.end_headers()  # No Content-Length. The client must count bytes.
        self.wfile.write(b'x'*int(self.path[1:]))

def fetch(port,size,accept):
    client=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
    try:
        client.request('GET','/'+str(size))
        response=client.getresponse()
        if response.status!=200:
            raise RuntimeError(response.status)
        data=bytearray()
        while chunk:=response.read(8192):
            if not accept(len(data)+len(chunk)):
                return 'reject'
            data.extend(chunk)
        assert len(data)==size
        return 'accept'
    finally:
        client.close()

if __name__=='__main__':
    out=Path(sys.argv[1])
    accept=runpy.run_path(str(out/'policy.py'))['accept_count']
    original={int(n):result for line in Path(sys.argv[2]).read_text().splitlines()
              if line.startswith('result ') for _,n,result in [line.split()]}
    expected={0:'accept',10485759:'accept',10485760:'accept',10485761:'reject'}
    assert original==expected,original
    with HTTPServer(('127.0.0.1',0),Response) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            for size,result in original.items():
                outcome=fetch(server.server_port,size,accept)
                print(size,'C#',result,'Python',outcome)
                assert outcome==result
        finally:
            server.shutdown()
            thread.join()
