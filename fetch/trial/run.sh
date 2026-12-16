#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
. fetch/sdk11.sh
rid=$("$sdk" --info | awk '$1=="RID:" {print $2;exit}')
case "$rid" in osx-*) cpu=$(sysctl -n machdep.cpu.brand_string);; linux-*) cpu=$(lscpu | awk -F': +' '/^Model name:/ {print $2;exit}');; *) exit 1;; esac
test -n "$cpu"
root="$PWD/fetch/bin/trial/$rid"
mkdir -p "$root"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
dotnet build khloe -c Release
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$work/tools"
core=$("$sdk" --list-runtimes | awk '/^Microsoft.NETCore.App 11[.]/ {v=$2; sub(/^.* \[/,""); sub(/]$/,""); print $0 "/" v "/System.Private.CoreLib.dll"}' | tail -1)
test -f "$core"
publish() {
    "$sdk" publish "$1/Fetch.csproj" -c Release -r "$rid" -p:NativeClient=true -warnaserror -o "$1/out"
}
for width in 4096 8192; do
    dir="$work/$width"
    mkdir -p "$dir/probe" "$dir/client"
    dotnet run --no-build -c Release --project khloe -- emit-fetch "$width" > "$dir/client/Download.g.cs"
    cp fetch/Fetch.csproj fetch/Program.cs "$dir/client/"
    cp "$dir/client/Download.g.cs" fetch/Fetch.csproj "$dir/probe/"
    cp fetch/trial/Probe.cs.txt "$dir/probe/Program.cs"
    publish "$dir/client"
    python3 fetch/check.py "$dir/client/out/plane-fetch"
    cp fetch/Proof.cs.txt "$dir/client/Proof.cs"
    "$sdk" build "$dir/client/Fetch.csproj" -c Release -p:NativeClient=true -p:PublishAot=false -warnaserror
    "$work/tools/dotnet-prove" "$dir/client/bin/Release/net11.0/plane-fetch.dll" --corelib "$core" --report json > "$dir/proof.json"
    publish "$dir/probe"
    "$dir/probe/out/plane-fetch" > "$dir/samples"
    mkdir -p "$root/$width"
    cp "$dir/client/out/plane-fetch" "$dir/client/Download.g.cs" "$dir/proof.json" "$dir/samples" "$root/$width/"
done
python3 fetch/trial/select_client.py --collect "$cpu" "$rid" "$("$sdk" --version)" "$(basename "$(dirname "$core")")" > "$work/report.json"
cp "$work/report.json" "$root/report.json"
echo "$root/report.json"
