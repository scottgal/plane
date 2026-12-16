"""Regression checks for the pinned packing experiment. Run after indexing."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

root, index = map(Path, sys.argv[1:])
project = root / "tests/Mostlylucid.Packing.Tests"
geometry = root / "src/Mostlylucid.Packing/Spatial/BoxGeometry.cs"
assert hashlib.sha256(geometry.read_bytes()).hexdigest() == "e19218ebbc54f74af6455c1ddf51440c60b3426c4dba6074c639706eef0d9201", "Re-review hand model after source changes"
results = ET.parse(project / "TestResults/run.trx").findall(".//{*}UnitTestResult")
cards = json.loads(index.read_text())
assert len(cards) == len(results) == 49
assert {c['Test'][:-2] for c in cards} == {r.attrib['testName'] for r in results if r.attrib['outcome'] == 'Passed'}
assert all(c['Paths'] for c in cards)
for c in cards:
    for item in [c, *c['Paths']]:
        path, line = item['Location'].rsplit(':',1)
        assert 0 < int(line) <= len((project/path).read_text().splitlines())
def find(query):
    return subprocess.check_output(['dotnet','bin/Release/net10.0/Plane.dll','find',index,query],text=True)
for q, test in [('cubes touch','TwoCubesCanTouch'),('stale group','AStaleGroup'),
                ('technician drying','StagesRelease'),('copies combines demands','ProblemCopies')]:
    assert test in find(q).splitlines()[0], q
assert 'BoxGeometry.Overlaps(' in find('cubes touch')
assert 'PackingProblem.PackingProblem(' in find('copies combines demands')
assert find('zzzzzzzzzz').strip() == 'No lexical match.'
assert subprocess.check_output(['z3','overlap.smt2'],text=True).splitlines()[:2] == ['unsat','sat']
print('PASS: 49 test identities and paths, four first hits, geometry and constructor links, empty retrieval, model and mutant')
