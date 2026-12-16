#!/bin/sh
set -eu
repo=${1:?Supply local lucidrag path}
repo=$(cd "$repo" && pwd -P)
cd "$(dirname "$0")/.."
work=$(mktemp -d)
work=$(cd "$work" && pwd -P)
echo "Retained in $work"
git -C "$repo" archive f4e48947db66dd5611c5053e2f1441435335d85b src/Directory.Build.props \
    src/Mostlylucid.DocSummarizer.Core.Tests src/Mostlylucid.DocSummarizer.Core \
    src/Mostlylucid.Summarizer.Core src/Mostlylucid.Storage.Core src/CodeSummarizer.Core > "$work/source.tar"
tar -xf "$work/source.tar" -C "$work"
tests="$work/src/Mostlylucid.DocSummarizer.Core.Tests"
dotnet build -c Release -p:NuGetAudit=false
dotnet test "$tests" -m:1 -c Release -p:NuGetAudit=false --filter 'FullyQualifiedName~WebFetcher'
dotnet bin/Release/net10.0/Plane.dll index "$tests/Mostlylucid.DocSummarizer.Core.Tests.csproj" web.index.json
dotnet bin/Release/net10.0/Plane.dll find web.index.json 'fetch a web page with http' > "$work/search.txt"
python3 web/derive.py "$work/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs" "$work/derived"
mkdir "$work/replay"
cp web/Replay.cs.txt "$work/replay/Program.cs"
cat > "$work/replay/Replay.csproj" <<'PROJECT'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>
  <ItemGroup><ProjectReference Include="../src/Mostlylucid.DocSummarizer.Core/Mostlylucid.DocSummarizer.Core.csproj"/></ItemGroup>
</Project>
PROJECT
dotnet run --project "$work/replay" -c Release -p:NuGetAudit=false -- 0 10485759 10485760 10485761 > "$work/replay.txt"
python3 web/fixture.py "$work/derived" "$work/replay.txt"
python3 web/state.py "$work"
python3 web/visibility.py "$work/state"
python3 web/check_publication.py "$work/state" "$work/src/Mostlylucid.DocSummarizer.Core/Services/WebFetcher.cs"
python3 web/check_effects.py "$work/state"
python3 web/check_origin.py "$work/state"
python3 web/check_retrieval.py "$work/state"
python3 web/check_refresh.py "$work/state"
python3 web/check_probes.py "$work/state"
