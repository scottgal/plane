"""Extract the allowed joint answers to a real xUnit assertion in an isolated checkout."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from boxes import ROOT, extract, variants
from discover import FIELDS, discover, identity, predict

HERE = Path(__file__).resolve().parent
PACKING = ROOT.parent.parent / 'mostlylucid.packing'
REVISION = 'f8e9ffd69bdd9392012ee71bb5e40112ba2f9544'
TEST = 'tests/Mostlylucid.Packing.Tests/BoxPackingTests.cs'
METHOD = 'TwoCubesCanTouchButCannotOccupyTheSamePosition'


def instrument(root):
    original = extract()['original']
    edits = variants(original, extended=True)
    edits['inverted'] = f'!({original})'
    geometry = root / 'src/Mostlylucid.Packing/Spatial/BoxGeometry.cs'
    source = geometry.read_text()
    if source.count(original) != 1:
        raise ValueError('Unexpected predicate')
    branches = ''.join(f'"{name}" => {code},\n' for name,code in edits.items())
    probe = (HERE/'TestGeometry.cs.txt').read_text().replace('CANDIDATES', branches)
    geometry.write_text(source.replace(original, 'Decide(a, b)').replace(
        '    public static bool Overlaps',probe+'    public static bool Overlaps'))

    test = root / TEST
    source = test.read_text()
    start = source.index('{',source.index('public void '+METHOD+'()'))
    suffix = ', choices.Problem.Conflicts.Count);'
    end = source.index(suffix,start) + len(suffix)
    prefix = '    private void CheckCount()\n    '+source[start:end]+'\n    }\n'
    names = ','.join(json.dumps(name) for name in edits)
    probe = (HERE/'TestProbe.cs.txt').read_text().replace('CANDIDATES',names)
    test.write_text(source[:end]+'\n        BoxGeometry.PastCount = true;'+
                    source[end:source.rindex('}')]+prefix+probe+'}\n')


def run_probe(method, extra=""):
    archive = subprocess.check_output(['git','archive','--format=zip',REVISION],cwd=PACKING)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            files.extractall(root)
        instrument(root)
        if extra:
            test = root / TEST
            test.write_text(test.read_text().rsplit('}',1)[0]+extra+'}\n')
        output = root/'observed.json'
        command = ['dotnet','test',str((root/TEST).parent),'-c','Release',
                   '-p:NuGetAudit=false','--filter',f'FullyQualifiedName~BoxPackingTests.{method}']
        subprocess.run(command,cwd=root,env=dict(os.environ,PLANE_OUTPUT=str(output)),
                       stdout=sys.stderr,check=True,timeout=120)
        return json.loads(output.read_text())


def collect():
    data = run_probe('PlaneProbe')
    if any(len(row) != len(FIELDS) for row in data['inputs']):
        raise ValueError('Invalid box input')
    inputs = [dict(zip(FIELDS,row)) for row in data.pop('inputs')]
    return dict(revision=REVISION, test=TEST, method=METHOD, inputs=inputs, **data)


def matches(recipe, report, distinct_origins=False):
    by_input = {identity(q['inputs']):q['answers'] for q in report['questions']}
    columns = [by_input[identity(case)] for case in recipe['inputs']]
    selected = []
    for name in columns[0]:
        bits = ''.join('1' if col[name] else '0' for col in columns)
        if bits not in recipe['accepted']:
            continue
        if distinct_origins:
            run = recipe['runs'].get(name, {})
            if run.get('outcome') != 'passed' or run.get('samePosition') is not False:
                continue
        selected.append(name)
    return selected


def index_test(recipe):
    previous = json.loads((HERE/'extended.json').read_text())
    report = discover(True, previous, required=recipe['inputs'])
    original = extract()['original']
    inverted = extract(f'!({original})')['model']
    if not inverted:
        raise ValueError('Inverted control was not translated')
    # The extra control runs in the xUnit probe, outside the saved catalogue.
    columns = {identity(q['inputs']):q for q in report['questions']}
    rows = []
    for case in recipe['inputs']:
        key = identity(case)
        answers = columns[key]['answers'].copy()
        answers.update(predict({'inverted':inverted}, key))
        rows.append(dict(inputs=case, answers=answers))
    for name in rows[0]['answers']:
        bits = ''.join('1' if row['answers'][name] else '0' for row in rows)
        if bits != recipe['runs'][name]['bits']:
            raise ValueError(f'Compiled disagreement for {name}')
    return dict(sourceHash=report['sourceHash'], fingerprints=report['fingerprints'],
                unsupported=report['unsupported'], questions=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--distinct-origins', action='store_true', help='also require separate final positions')
    parser.add_argument('--build', action='store_true', help='run the pinned test and rebuild evidence')
    args = parser.parse_args()
    if args.build:
        recipe = collect()
        print(json.dumps(dict(recipe=recipe, index=index_test(recipe)), indent=2))
    else:
        evidence = json.loads((HERE/'recipe.json').read_text())
        print(*matches(evidence['recipe'], evidence['index'], args.distinct_origins))
