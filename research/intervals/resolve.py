"""Use the existing catalogue first. Generate only for a demonstrated gap."""
import argparse
from itertools import product
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

from acceptance import RULES, check, contract, expected, lookup, stamp
from boxes import ROOT, extract, variants
from discover import fingerprint
from test_recipe import HERE, METHOD, PACKING, REVISION, TEST

KHLOE = ROOT/'khloe/bin/Release/net10.0/Khloe.dll'


def proposals(code):
    result = subprocess.run(['dotnet',KHLOE,'box-edits'],input=code,text=True,
                            capture_output=True,check=True,timeout=20)
    # Only compile an exact one-token edit to the pinned local source.
    allowed = {code[:m.start()]+('<' if m[0]=='<=' else '<=')+code[m.end():]
               for m in re.finditer('<=?',code)}
    edits = json.loads(result.stdout)
    if set(edits) != allowed:
        raise ValueError('Unexpected edit set')
    return edits


def application(original, candidate, rule):
    archive = subprocess.check_output(['git','archive','--format=zip',REVISION],cwd=PACKING)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            files.extractall(root)
        geometry = root/'src/Mostlylucid.Packing/Spatial/BoxGeometry.cs'
        text = geometry.read_text()
        if text.count(original) != 1:
            raise ValueError('Unexpected packing source')
        geometry.write_text(text.replace(original,candidate))
        test = root/TEST
        source = test.read_text()
        pos = source.index('BoxPacking.Verify(container, choices, result);',source.index(METHOD))
        extra = ['Assert.Equal(2, result.Selected.Select(id => choices.Placements[id].Position).Distinct().Count());']
        for x,y,z in product(range(-2,3),repeat=3):
            collision = expected(rule,(0,0,0,1,1,1,x,y,z,1,1,1))
            extra.append(f'Assert.{collision}(BoxGeometry.Overlaps(new(new(1,1,1),new(0,0,0)),'
                         f' new(new(1,1,1),new({x},{y},{z}))));')
        test.write_text(source[:pos]+'\n        '.join(extra)+'\n        '+source[pos:])
        command = ['dotnet','test',str(test.parent),'-c','Release','-p:NuGetAudit=false',
                   '--logger','trx;LogFileName=run.trx','--results-directory',str(root)]
        subprocess.run(command,cwd=root,stdout=sys.stderr,check=True,timeout=180)
        tests = ET.parse(root/'run.trx').findall('.//{*}UnitTestResult')
        if not any(t.get('testName','').endswith('.'+METHOD) for t in tests) or any(
                t.get('outcome')!='Passed' for t in tests):
            raise ValueError('Missing or unsuccessful application check')
        return len(tests)


def generate(evidence, report, rule):
    source = extract()
    if source['sourceHash'] != evidence['index']['sourceHash']:
        raise ValueError('Source revision mismatch')
    parents = variants(source['original'],extended=True)
    attempts = []
    for name in report['rules'][rule]['checks']:
        if fingerprint(extract(parents[name])['model']) != evidence['index']['fingerprints'][name]:
            raise ValueError('Parent model mismatch')
        for code in proposals(parents[name]):
            model = extract(code)['model']
            status = check(model,rule)['status'] if model else 'unsupported'
            attempts.append(status)
            if status == 'proved':
                count = application(source['original'],code,rule)
                return dict(rule=rule, contractHash=fingerprint(contract(rule)), recipeHash=stamp(evidence),
                            revision=REVISION, parent=name, placements=125, attempts=attempts, testsPassed=count,
                            modelHash=fingerprint(model), source=code)
    raise ValueError('No verified single edit')


def resolve(evidence, report, rule, directory):
    result = lookup(evidence,report,rule)
    if result['status'] != 'noMatch':
        return result
    key = stamp([REVISION,stamp(evidence),fingerprint(contract(rule))])
    path = directory/(key+'.json')
    if path.exists():
        record = json.loads(path.read_text())
        entry = record['entry']
        if (stamp(entry) != record['digest'] or entry['rule'] != rule or entry['revision'] != REVISION
                or entry['recipeHash'] != stamp(evidence) or entry['contractHash'] != fingerprint(contract(rule))
                or entry['attempts'][-1] != 'proved' or entry['testsPassed'] < 1 or entry.get('placements') != 125):
            raise ValueError('Invalid saved entry')
        return dict(status='reused',entry=entry)
    entry = generate(evidence,report,rule)
    directory.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=directory,delete=False) as tmp:
        json.dump(dict(digest=stamp(entry),entry=entry),tmp,indent=2)
        tmp.write('\n')
    Path(tmp.name).replace(path)
    return dict(status='generated',entry=entry)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rule',choices=RULES)
    parser.add_argument('--catalogue',type=Path,default=HERE/'generated')
    args = parser.parse_args()
    print(json.dumps(resolve(json.loads((HERE/'recipe.json').read_text()),
                             json.loads((HERE/'acceptance.json').read_text()),
                             args.rule,args.catalogue),indent=2))
