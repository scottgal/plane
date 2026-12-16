#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
tmp=$(mktemp -d)
echo "Raw benchmark artefacts in $tmp"
. khloe/prepare.sh
cp khloe/perf/Bench.csproj "$tmp/"
cp khloe/perf/Bench.cs.txt "$tmp/Program.cs"
(cd "$tmp" && dotnet run -c Release --project Bench.csproj -p:NuGetAudit=false)
