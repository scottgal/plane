"""Score model suggestions against the observed effects of trusted tiny adapters."""
import hashlib
import inspect
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'web'))
import callers

host = 'http://127.0.0.1:19434'
model = sys.argv[1]
inverse = sys.argv[2:] == ['--inverse']


def api(path, data=None):
    request = urllib.request.Request(host+path, data=json.dumps(data).encode() if data else None,
                                     headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.load(response)


def expected(fn, event):
    def read(chunks, write):
        write(b'x')
        if event == 'interruption':
            raise OSError()
        return event == 'success'
    output = bytearray(b'prior')
    try:
        fn(read, (), output)
    except OSError:
        assert event == 'interruption'
    return output != b'prior'


def predict(fn, event):
    action = dict(success='returns True', rejection='returns False', interruption='raises OSError')[event]
    state = f"""This Python function is called with an existing bytearray output.
reader calls its write callback once with b'x', then {action}. Trace that path.
{inspect.getsource(fn)}"""
    question = dict(type='noul', instructions='After this function exits, including by exception, did output gain the byte x?',
                    criteria={'true':'The caller can observe x in output.', 'false':'The caller sees no new bytes.'})
    if inverse:
        question = dict(type='noul', instructions='After this function exits, including by exception, is output unchanged?',
                        criteria={'true':'The caller sees no new bytes.', 'false':'The caller can observe x in output.'})
    start = time.monotonic()
    result = api('/v1/systemone',dict(model=model,state=state,questions={'unchanged' if inverse else 'visible':question}))
    return result['answers']['unchanged' if inverse else 'visible']['noul'], round((time.monotonic()-start)*1000,1)


fixtures = [callers.first, callers.second, callers.third, callers.fourth,
            callers.fifth, callers.sixth, callers.seventh, callers.eighth]
predict(fixtures[0],'success')
info = next(m for m in api('/api/ps')['models'] if m['name'] in (model,model+':latest'))
rows = []
for fn in fixtures:
    for event in ['success','rejection','interruption']:
        score, elapsed = predict(fn,event)
        truth = expected(fn,event) != inverse
        rows.append(dict(adapter=fn.__name__,event=event,expected=truth,score=score,ms=elapsed))
correct = sum((r['score']>=0.5)==r['expected'] for r in rows)
print(json.dumps(dict(model=model,inverse=inverse,digest=info['digest'],vram=info['size_vram'],loaded=info['size'],
                      fixtureHash=hashlib.sha256(Path(callers.__file__).read_bytes()).hexdigest(),
                      correct=correct,medianMs=statistics.median(r['ms'] for r in rows),rows=rows),indent=2))
