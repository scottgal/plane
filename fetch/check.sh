#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dotnet run --project khloe -- emit-fetch > "$tmp/generated"
diff -u fetch/Download.g.cs "$tmp/generated"
dotnet build fetch -c Release
python3 fetch/check.py
if [ "${1:-}" = "--native" ]; then
    sh fetch/native.sh
fi
cp fetch/Fetch.csproj fetch/Program.cs fetch/Download.g.cs "$tmp/"
cp fetch/Proof.cs.txt "$tmp/Proof.cs"
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$tmp/tools"
prove() {
    "$tmp/tools/dotnet-prove" "$@" --report json > "$tmp/report.json" || { cat "$tmp/report.json"; exit 1; }
python3 - "$tmp/report.json" <<'PY'
import json,sys
checks = [c for c in json.load(open(sys.argv[1]))['checks'] if c['signature'].startswith('Proof::')]
if {c['method'] for c in checks} != {'Step','IncompleteNeverPublishes','CorruptionNeverPublishes','LengthAndLimit'} or any(c['status']!='proved' for c in checks):
    raise SystemExit(str([(c['method'],c['status'],c['message']) for c in checks]))
print('IL proved:', ', '.join(c['method'] for c in checks))
PY
}
dotnet build -c Release "$tmp/Fetch.csproj" -v quiet
prove "$tmp/bin/Release/net10.0/plane-fetch.dll"
if [ "${1:-}" = "--native" ]; then
    . fetch/sdk11.sh
    "$sdk" build -c Release "$tmp/Fetch.csproj" -p:NativeClient=true -p:PublishAot=false -v quiet
    core=$("$sdk" --list-runtimes | awk '/^Microsoft.NETCore.App 11[.]/ { sub(/^.* \[/,"", $0); sub(/]$/,"",$0); print $0 }' | tail -1)
    version=$("$sdk" --list-runtimes | awk '/^Microsoft.NETCore.App 11[.]/ { print $2 }' | tail -1)
    test -f "$core/$version/System.Private.CoreLib.dll"
    echo "Checking .NET 11 IL with CoreLib $version"
    prove "$tmp/bin/Release/net11.0/plane-fetch.dll" --corelib "$core/$version/System.Private.CoreLib.dll"
fi
