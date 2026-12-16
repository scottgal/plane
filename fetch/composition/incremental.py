"""Session-local proof reuse. Each variant starts from the same clean baseline."""
import hashlib
import json
import subprocess


def closure(graph, name):
    result = {}
    def visit(key):
        if key not in result:
            node = graph['nodes'][key]
            result[key] = node
            for callee in node['calls']:
                visit(callee)
    visit(graph['roots'][name])
    return result


def plan(before, after, proved):
    changes = {}
    for name in after['roots']:
        old = closure(before, name) if name in before['roots'] else {}
        new = closure(after, name)
        reasons = sorted(k for k in old.keys() | new.keys() if old.get(k) != new.get(k))
        if proved.get(name) != 'proved':
            reasons.append('no positive evidence')
        if reasons:
            changes[name] = reasons
    return changes


def affected(changes, groups):
    dirty = set(changes)
    parents = {}
    for name, children in groups.items():
        causes = sorted(dirty.intersection(children))
        if causes:
            parents[name] = causes
            dirty.add(name)
    return parents


class Replay:
    def __init__(self, tool, core, groups):
        self.tool = tool
        self.core = core
        self.groups = groups
        self.baseline = None
        self.runs = {}

    def predict(self, dll, verifier):
        graph = json.loads(subprocess.check_output(['dotnet', self.tool, 'proof-closure', dll], timeout=30))
        if self.baseline is None:
            self.baseline = graph
            return None
        if graph['roots'] != self.baseline['roots']:
            raise ValueError('Obligation set changed')
        changes = plan(self.baseline, graph, self.states)
        states = dict(self.states)
        for name in changes:
            proc = subprocess.run([verifier, dll, '--corelib', self.core, '--only', name, '--report','json'],
                                  capture_output=True, text=True, timeout=60)
            report = json.loads(proc.stdout)
            if report['error'] or len(report['checks']) != 1:
                raise ValueError((name, proc.stdout))
            row = report['checks'][0]
            if (row['signature'].split('(')[0] != graph['roots'][name] or
                    row['status'] not in ('proved','refuted') or proc.returncode != int(row['status']=='refuted')):
                raise ValueError((name, row))
            states[name] = row['status']
        return changes, states

    def compare(self, name, prediction, clean, aggregate):
        if prediction is None:
            if name != 'original' or clean.keys() != self.baseline['roots'].keys() or set(clean.values()) != {'proved'}:
                raise ValueError('Need a fully proved original')
            self.states = dict(clean)
            return
        changes, predicted = prediction
        if predicted != clean or aggregate(predicted) != aggregate(clean):
            raise ValueError((name, predicted, clean))
        self.runs[name] = dict(rechecked=changes, invalidated=affected(changes,self.groups),
                               reused=len(clean)-len(changes),
                               refuted=sorted(k for k,v in predicted.items() if v == 'refuted'),
                               matchesClean=True)

    def evidence(self):
        total = len(self.states)*len(self.runs)
        return dict(corelibSha256=hashlib.sha256(self.core.read_bytes()).hexdigest(),
                    tool='DotNetProve 0.1.6', baseline=self.baseline, groups=self.groups,
                    fullChecksAfterBaseline=total, reused=sum(r['reused'] for r in self.runs.values()),
                    variants=self.runs)
