#!/bin/sh
# Run only against the trusted pinned checkout. See experiment.sh.
set -eu
repo=${1:?Supply path to mostlylucid.packing}
repo=$(cd "$repo" && pwd -P)
cd "$(dirname "$0")"
log=$(mktemp)
if ! sh experiment.sh "$repo" > "$log" 2>&1; then
    cat "$log" >&2
    exit 1
fi
cat "$log"
work=$(sed -n 's/^Keeping experiment in //p' "$log")
cp "$work/packing.index.json" spike.index.json
python3 spike.py
python3 verify.py "$work"
