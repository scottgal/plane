#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
. fetch/sdk11.sh
rid=$("$sdk" --info | awk '$1=="RID:" {print $2;exit}')
test -n "$rid"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp fetch/Fetch.csproj fetch/Program.cs "$tmp/"
case "${1:-}" in
    "") python3 khloe/gap/reuse.py > "$tmp/Guard.cs" ;;
    --repair) DOTNET11="$sdk" python3 khloe/gap/check_repair.py --emit > "$tmp/Guard.cs" ;;
    *) exit 2 ;;
esac
python3 - "$tmp" <<'PY'
from pathlib import Path
import sys
out = Path(sys.argv[1])
name = (out/'Guard.cs').read_text().split()[2]
stub = 'public static bool Reject(int count, int length) => '
old = stub + 'count + length > Limit;'
text = Path('fetch/Download.g.cs').read_text()
if text.count(old) != 1:
    raise SystemExit('Unexpected fetch adapter')
(out/'Download.g.cs').write_text(text.replace(old, stub + name + '.Reject(count, length, Limit);'))
PY
"$sdk" publish "$tmp/Fetch.csproj" -c Release -r "$rid" -p:NativeClient=true -warnaserror -o "$tmp/out"
python3 fetch/check.py "$tmp/out/plane-fetch"
