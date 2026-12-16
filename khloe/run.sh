#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 web/check_strategy.py
python3 web/strategy.py > "$tmp/strategy"
diff -u khloe/strategy.json "$tmp/strategy"
cmp khloe/first.txt khloe/transferred.txt
dotnet run --project khloe -- test
for pair in 'contract contract.txt' 'emit emitted.txt' 'roundtrip recovered.json' 'render steps.txt'; do
    dotnet run --no-build --project khloe -- "${pair% *}" > "$tmp/result"
    diff -u "khloe/${pair#* }" "$tmp/result"
done
for snapshot in first second guided emitted steps-response; do
    status=0
    sh khloe/verify.sh "$snapshot.txt" > "$tmp/result" || status=$?
    echo "$snapshot $(tail -1 "$tmp/result")"
    case "$snapshot" in
        first|second) test "$status" = 1 && grep -qx '8/72 passed' "$tmp/result" || exit 1 ;;
        *) test "$status" = 0 && grep -qx '72/72 passed' "$tmp/result" || exit 1 ;;
    esac
done
