#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. fetch/sdk11.sh
rid=$("$sdk" --info | awk '$1=="RID:" {print $2;exit}')
test -n "$rid"
"$sdk" build fetch/Fetch.csproj -c Release -p:NativeClient=true -p:PublishAot=false -warnaserror
"$sdk" publish fetch/Fetch.csproj -c Release -p:NativeClient=true -r "$rid" -warnaserror
binary="fetch/bin/Release/net11.0/$rid/publish/plane-fetch"
case "$rid" in win-*) binary="$binary.exe";; esac
echo "Native executable: $binary"
wc -c "$binary"
managed=fetch/bin/Release/net11.0/plane-fetch.dll
python3 fetch/check.py "$sdk" "$managed"
python3 fetch/check.py "$binary"
python3 fetch/compare.py "$sdk" "$managed" "$binary"
