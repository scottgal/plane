#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
. khloe/prepare.sh
cat > "$tmp/Replay.csproj" <<'PROJECT'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings><Nullable>enable</Nullable></PropertyGroup>
</Project>
PROJECT
cp khloe/StreamChecks.cs.txt "$tmp/Program.cs"
dotnet run --project "$tmp/Replay.csproj" -c Release
