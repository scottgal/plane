"""Run explicitly with python3 verify_boxes.py after a Release build of Plane."""
from itertools import product
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from boxes import SOURCE, build, extract, variants


class BoxTests(unittest.TestCase):
    def test_index(self):
        result = build()
        self.assertEqual(result, json.loads(Path(__file__).with_name('boxes.json').read_text()))
        original = json.loads(Path(__file__).with_name('rows.json').read_text())
        for name, row in original.items():
            self.assertEqual(result['rows'][name], row)
        self.assertEqual(result['allow'], ['strict', 'noSeparation'])
        self.assertEqual(result['reject'], ['inclusive'])
        self.assertEqual(set(result['rows']['narrowAddition'].values()), {'unknown'})

    def test_unsupported(self):
        for expression in ('', 'true', 'a.Position.X < Foo(b)', 'a.Position.X < b.Position.T',
                           'a.Position.X < (long)(b.Position.X + b.Size.Width)'):
            self.assertIsNone(extract(expression)['model'], expression)

    def test_compiled_predictions(self):
        original = extract()['original']
        code = SOURCE.read_text()
        self.assertEqual(code.count(original), 1)
        edits = variants(original)
        methods = [f'public static bool {name}(PlacedBox a, PlacedBox b) => {expr};'
                   for name, expr in edits.items() if name != 'strict']
        code = code.replace('public static bool Overlaps', '\n'.join(methods)+'\npublic static bool Overlaps')
        calls = ','.join('BoxGeometry.'+('Overlaps' if name == 'strict' else name)+'(a,b)'
                         for name in edits)
        cases = [(0, 0, 0, x, y, z) for x,y,z in product(range(-2,3), repeat=3)]
        cases.append((2147483647, 0, 0, 2147483647, 0, 0))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path/'Boxes.csproj').write_text("""<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup><TargetFramework>net10.0</TargetFramework><OutputType>Exe</OutputType>
<ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>""")
            (path/'BoxGeometry.cs').write_text(code)
            (path/'Program.cs').write_text("""using Mostlylucid.Packing.Spatial;
var unit = new Box3D(1,1,1);
while (Console.ReadLine() is { } line)
{
    var p = Array.ConvertAll(line.Split(','), int.Parse);
    var a = new PlacedBox(unit,new(p[0],p[1],p[2]));
    var b = new PlacedBox(unit,new(p[3],p[4],p[5]));
    Console.WriteLine(string.Join(",", new bool[] { """+calls+""" }));
}
""")
            subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=path,
                           check=True,stdout=subprocess.DEVNULL)
            outputs = subprocess.run(['dotnet','bin/Release/net10.0/Boxes.dll'],cwd=path,
                                     input=''.join(','.join(map(str,row))+'\n' for row in cases),
                                     capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertEqual(len(outputs), len(cases))
        for (_,_,_,x,y,z), line in zip(cases[:-1], outputs[:-1]):
            overlap = x == y == z == 0
            closed = max(abs(x),abs(y),abs(z)) <= 1
            asymmetric = x in (-1,0) and y == z == 0
            self.assertEqual(line.split(','), list(map(str,[overlap,overlap,closed,asymmetric,overlap])))
        self.assertEqual(outputs[-1], 'True,True,True,True,False')


if __name__ == '__main__':
    unittest.main()
