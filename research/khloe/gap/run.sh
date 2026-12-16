#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
. fetch/sdk11.sh
gap=khloe/gap
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 "$gap/generate.py" > "$tmp/Candidates.cs"
cp "$gap/Program.cs.txt" "$tmp/Program.cs"
sed 's/net10.0/net11.0/' khloe/il/Probe.csproj > "$tmp/Probe.csproj"
"$sdk" build "$tmp/Probe.csproj" -c Release -warnaserror >&2
dll="$tmp/bin/Release/net11.0/Probe.dll"
"$sdk" "$dll" > "$tmp/runtime"
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$tmp/tools" >&2
core=$("$sdk" --list-runtimes | awk '/^Microsoft.NETCore.App 11[.]/ {v=$2; sub(/^.* \[/,""); sub(/]$/,""); print $0 "/" v "/System.Private.CoreLib.dll"}' | tail -1)
test -f "$core"
status=0
"$tmp/tools/dotnet-prove" "$dll" --corelib "$core" --timeout 10 --report json > "$tmp/report" || status=$?
test "$status" = 1
cat "$tmp/runtime" >&2
python3 "$gap/record.py" "$tmp" "$sdk" "$dll" "$core"
