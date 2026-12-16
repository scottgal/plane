#!/bin/sh
# Replay runs only this local fixture and a reviewed generated snapshot.
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
dotnet run --project khloe -- emit-il > "$tmp/Candidate.cs"
diff -u khloe/il/Candidate.cs.txt "$tmp/Candidate.cs"
cp khloe/il/Specs.cs.txt "$tmp/Specs.cs"
cp khloe/Checks.cs.txt "$tmp/Program.cs"
cp khloe/il/Probe.csproj "$tmp/"
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$tmp/tools" >&2
dotnet build "$tmp/Probe.csproj" -c Release -v quiet >&2
dll="$tmp/bin/Release/net10.0/Probe.dll"
dotnet "$dll" >&2
status=0
"$tmp/tools/dotnet-prove" "$dll" --replay --timeout 10 --report json > "$tmp/results.json" || status=$?
# The negative controls and the intentionally unsupported check must not pass.
test "$status" = 1 || { cat "$tmp/results.json" >&2; exit 1; }
python3 khloe/il/check.py "$tmp/results.json" "$dll"
