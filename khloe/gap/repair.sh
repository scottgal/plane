#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
. fetch/sdk11.sh
DOTNET11="$sdk" python3 khloe/gap/check_repair.py
