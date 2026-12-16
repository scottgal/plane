#!/bin/sh
# Run only against trusted local repositories. Building a project can run code.
set -eu
repo=${1:?Supply path to mostlylucid.packing}
revision=f8e9ffd69bdd9392012ee71bb5e40112ba2f9544
work=$(mktemp -d)
work=$(cd "$work" && pwd -P)
echo "Keeping experiment in $work"
git -C "$repo" archive "$revision" > "$work/source.tar"
mkdir "$work/packing" "$work/mutant"
tar -xf "$work/source.tar" -C "$work/packing"
tar -xf "$work/source.tar" -C "$work/mutant"
cd "$(dirname "$0")"
project=tests/Mostlylucid.Packing.Tests/Mostlylucid.Packing.Tests.csproj
dotnet build -c Release
dotnet test -m:1 "$work/packing/$project" -c Release --logger 'trx;LogFileName=run.trx'
dotnet bin/Release/net10.0/Plane.dll index "$work/packing/$project" "$work/packing.index.json"
python3 check.py "$work/packing" "$work/packing.index.json"
python3 - "$work/mutant/src/Mostlylucid.Packing/Spatial/BoxGeometry.cs" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[-1])
s = p.read_text()
assert s.count('b.Position.X < (long)a.Position.X') == 1
p.write_text(s.replace('b.Position.X < (long)a.Position.X','b.Position.X <= (long)a.Position.X'))
PY
if dotnet test -m:1 "$work/mutant/$project" -c Release --filter FullyQualifiedName~TwoCubesCanTouch > "$work/mutation.log" 2>&1; then
  echo 'Mutant survived' >&2
  exit 1
fi
grep -E 'Expected: +2$' "$work/mutation.log"
grep -E 'Actual: +3$' "$work/mutation.log"
echo "Touching-box mutant detected. Index at $work/packing.index.json"
