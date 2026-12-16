"""Look up an existing scalar by its numeric contract, then check a second caller."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

from acceptance import stamp
from salon import HERE, TEMPLATES, write_client
from test_recipe import PACKING, REVISION

ROOMS = HERE/'rooms'
LIMIT = 1440
PERIOD = 'src/Mostlylucid.Packing/Calendar/Definitions.cs'


def register(files, proof):
    prior = json.loads((TEMPLATES/'derived.json').read_text())['checked']
    if (stamp(files) != proof['clientHash'] or prior['clientHash'] != proof['parent']
            or proof['il'].get('SameTechnicianAndSharedMinute') != 'proved'):
        raise ValueError('Scalar evidence mismatch')
    record = dict(source=files['Calendar.cs'], licence=files['packing.LICENSE'],
                  project=files['Salon.csproj'], proof=proof, parent=prior,
                  proofSpec=stamp((TEMPLATES/'Proof.cs.txt').read_text()),
                  contract=dict(maxEnd=LIMIT, interval='half-open', resource='nonnegative-int32'))
    return dict(entry=record,digest=stamp(record))


def rebuild(prover):
    """Re-run specialisation. Keep runtime-specific measurements separate."""
    from specialise import build
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)/'salon'
        proof = build(prover, root)
        return register({p.name:p.read_text() for p in root.iterdir()}, proof)


def load():
    saved = json.loads((ROOMS/'scalar.json').read_text())
    entry = saved['entry']
    if saved['digest'] != stamp(entry):
        raise ValueError('Changed scalar catalogue entry')
    files = {'Calendar.cs':entry['source'], 'packing.LICENSE':entry['licence'],
             'Salon.csproj':entry['project'],'Program.cs':(TEMPLATES/'Program.cs.txt').read_text()}
    if register(files,json.loads((TEMPLATES/'specialised.json').read_text())) != saved:
        raise ValueError('Changed proof or lineage')
    return saved


def lookup(minutes,days=7):
    if any(type(v) is not int or v < 1 for v in (minutes,days)) or 1440 % minutes or days > 365:
        raise ValueError('Use whole days up to 365 and a positive whole-minute divisor of a day')
    saved = load()
    slots = days * 1440 // minutes
    limit = saved['entry']['contract']['maxEnd']
    decision = dict(minutes=minutes,days=days,slots=slots,maxEnd=limit,parent=saved['digest'])
    if slots > limit:
        return dict(**decision,status='outsideEvidence',firstUnsupported=[limit,limit+1]),None
    entry = saved['entry']
    files = {'Calendar.cs':entry['source'],'packing.LICENSE':entry['licence'],
             'Rooms.csproj':entry['project'],'Program.cs':(ROOMS/'Program.cs.txt').read_text(),
             'Rooms.cs':render('Rooms',decision)}
    return dict(**decision,status='covered',clientHash=stamp(files)),files


def render(name, decision):
    return ((ROOMS/(name+'.cs.txt')).read_text().replace('MINUTES',str(decision['minutes']))
            .replace('SLOTS',str(decision['slots'])))


def compare(decision, files):
    if stamp(files) != decision['clientHash']:
        raise ValueError('Changed application')
    source = subprocess.check_output(['git','show',REVISION+':'+PERIOD],cwd=PACKING,text=True)
    reference = source[:source.index('public sealed record CalendarResource')]
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        write_client({**files,'Program.cs':render('Compare',decision),'Reference.cs':reference},root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True,timeout=90)
        count = int(subprocess.check_output(['dotnet','bin/Release/net10.0/Rooms.dll'],cwd=root,
                                            text=True,timeout=30))
        if count <= 0:
            raise ValueError('No checks ran')
        return dict(decision,status='checked',comparisons=count,referenceRevision=REVISION)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rebuild',action='store_true',help='print fresh catalogue evidence')
    parser.add_argument('--minutes',type=int,default=15)
    parser.add_argument('--days',type=int,default=7)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    if args.rebuild:
        print(json.dumps(rebuild('dotnet-prove'),indent=2))
        raise SystemExit(0)
    decision, files = lookup(args.minutes,args.days)
    if args.emit and files:
        decision = compare(decision,files)
        args.emit.mkdir(parents=True,exist_ok=False)
        write_client(files,args.emit)
    print(json.dumps(decision,indent=2))
