"""Check extraction and replay the touching counterexample on real C#."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from spike import load, symbols

def assess(observed, required):
    if observed is None:
        return 'unknown'
    return 'supported' if observed == required else 'contradicted'

def control(root):
    file = 'src/Mostlylucid.Packing/Spatial/BoxGeometry.cs'
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        (path/'Probe.csproj').write_text('''<Project Sdk="Microsoft.NET.Sdk">
          <PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
          <ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>''')
        (path/'Program.cs').write_text('''using Mostlylucid.Packing.Spatial;
var cube = new Box3D(1,1,1);
var a = new PlacedBox(cube,new(0,0,0));
foreach (var x in new[] {0,1,2})
    Console.Write(BoxGeometry.Overlaps(a,new(cube,new(x,0,0))) ? "1" : "0");
''')
        for folder,expected in [('packing','100'),('mutant','110')]:
            data = (root/folder/file).read_bytes()
            if folder=='packing':
                assert hashlib.sha256(data).hexdigest()=='e19218ebbc54f74af6455c1ddf51440c60b3426c4dba6074c639706eef0d9201'
            (path/'BoxGeometry.cs').write_bytes(data)
            subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=path,check=True,stdout=subprocess.DEVNULL)
            bits = subprocess.check_output(['dotnet','bin/Release/net10.0/Probe.dll'],cwd=path,text=True)
            assert bits==expected,(folder,bits)
            for policy in [False,True]:
                expected_status = 'supported' if policy==(folder=='mutant') else 'contradicted'
                assert assess(bits[1]=='1',policy)==expected_status
                assert assess(None,policy)=='unknown'
            print(folder,bits,'both policies and withheld evidence passed')

def checks():
    cards=load('spike.index.json')
    card=next(c for c in cards if 'ProblemCopies' in c['Test'])
    observations=card['Observations']
    assert len(observations)==2
    for o,value in zip(observations,['3','8']):
        assert o['Text'].index('new PackingProblem') < o['Text'].index('demands[0]') < o['Text'].index('features[0]')
        assert o['Text'].endswith('equal '+value+'.')
        assert len(o['Spans'])==6
    assert observations[0]['Spans'][-1]!=observations[1]['Spans'][-1]
    lookup={c['Test']:c for c in cards}
    report=load('rankings.json')
    assert len(report['arms'])==5
    for name,arm in report['arms'].items():
        assert len(arm['results'])==13
        for row in arm['results']:
            if name!='lexical':
                assert set(row['tests'])==set(lookup)
            assert row['symbols']==symbols(row['tests'],lookup)
            assert row['decision']=='unassessed'
    print('PASS: array trace, distinct assertions, all ranking paths and abstentions')

if __name__=='__main__':
    if not __debug__:
        sys.exit('Run without -O')
    checks()
    control(Path(sys.argv[1]))
