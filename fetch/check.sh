#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dotnet run --project khloe -- emit-fetch > "$tmp/generated"
diff -u fetch/Download.g.cs "$tmp/generated"
dotnet build fetch -c Release
python3 fetch/check.py
cp fetch/Fetch.csproj fetch/Program.cs fetch/Download.g.cs "$tmp/"
cp fetch/Proof.cs.txt "$tmp/Proof.cs"
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$tmp/tools"
dotnet build -c Release "$tmp/Fetch.csproj" -v quiet
"$tmp/tools/dotnet-prove" "$tmp/bin/Release/net10.0/plane-fetch.dll" --report json > "$tmp/report.json" || { cat "$tmp/report.json"; exit 1; }
python3 - "$tmp/report.json" <<'PY'
import json,sys
checks = [c for c in json.load(open(sys.argv[1]))['checks'] if c['signature'].startswith('Proof::')]
if {c['method'] for c in checks} != {'Step','IncompleteNeverPublishes','CorruptionNeverPublishes','LengthAndLimit'} or any(c['status']!='proved' for c in checks):
    raise SystemExit(str([(c['method'],c['status'],c['message']) for c in checks]))
print('IL proved:', ', '.join(c['method'] for c in checks))
PY
