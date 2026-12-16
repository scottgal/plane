"""Compile the reviewed geometry and its fixed controls in a temporary project."""
from pathlib import Path
import subprocess
import tempfile

from boxes import SOURCE, extract, variants


def replay(cases, extended=False, revised=False):
    original = extract()['original']
    code = SOURCE.read_text()
    if code.count(original) != 1:
        raise ValueError("Ambiguous target")
    edits = variants(original, extended, revised)
    methods = [f'public static bool {name}(PlacedBox a, PlacedBox b) => {expr};'
               for name, expr in edits.items() if name != 'strict']
    code = code.replace('public static bool Overlaps', '\n'.join(methods)+'\npublic static bool Overlaps')
    calls = ','.join('BoxGeometry.'+('Overlaps' if name == 'strict' else name)+'(a,b)'
                     for name in edits)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path/'Boxes.csproj').write_text("""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>""")
        (path/'BoxGeometry.cs').write_text(code)
        (path/'Program.cs').write_text("""using Mostlylucid.Packing.Spatial;

while (Console.ReadLine() is { } line)
{
    var p = Array.ConvertAll(line.Split(','), int.Parse);
    var a = new PlacedBox(new(p[3],p[4],p[5]),new(p[0],p[1],p[2]));
    var b = new PlacedBox(new(p[9],p[10],p[11]),new(p[6],p[7],p[8]));
    Console.WriteLine(string.Join(",", new bool[] { """+calls+""" }));
}
""")
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=path,
                       check=True,stdout=subprocess.DEVNULL)
        outputs = subprocess.run(['dotnet','bin/Release/net10.0/Boxes.dll'],cwd=path,
                                 input=''.join(','.join(map(str,row))+'\n' for row in cases),
                                 capture_output=True, text=True, check=True).stdout.splitlines()
    if len(outputs) != len(cases):
        raise ValueError('Missing compiled result')
    results = []
    for line in outputs:
        flags = line.split(',')
        if len(flags) != len(edits) or not set(flags) <= {'True','False'}:
            raise ValueError('Invalid compiled output')
        results.append(dict(zip(edits, (flag == 'True' for flag in flags))))
    return results
