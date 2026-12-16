#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
. fetch/sdk11.sh
dotnet build Plane.csproj -c Release -warnaserror >&2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [ "${1:-}" = "--progress" ] || [ "${1:-}" = "--observations" ]; then
    dotnet tool install ilspycmd --version 10.1.0.8386 --tool-path "$tmp/tools" >&2
    if [ "$1" = "--observations" ]; then
        python3 fetch/composition/observations.py --build "$tmp" "$sdk"
        exit
    fi
    python3 fetch/composition/progress.py "$sdk" "$tmp/tools/ilspycmd"
    exit
fi
dotnet tool install DotNetProve --version 0.1.6 --tool-path "$tmp/tools" >&2
core=$("$sdk" --list-runtimes | awk '/^Microsoft.NETCore.App 11[.]/ {v=$2; sub(/^.* \[/,""); sub(/]$/,""); print $0 "/" v "/System.Private.CoreLib.dll"}' | tail -1)
test -f "$core"
if [ "${1:-}" = "--phases" ] || [ "${1:-}" = "--predict" ] || [ "${1:-}" = "--strategies" ] || [ "${1:-}" = "--contracts" ] || [ "${1:-}" = "--parents" ]; then
    dotnet tool install ilspycmd --version 10.1.0.8386 --tool-path "$tmp/tools" >&2
    if [ "$1" = "--phases" ]; then
        python3 fetch/composition/phases.py --build "$tmp" "$sdk" "$core"
        exit
    fi
    python3 "fetch/composition/${1#--}.py" "$tmp" "$sdk" "$core"
    exit
fi
if [ "${1:-}" = "--stream" ] || [ "${1:-}" = "--stream-crossing" ]; then
    dotnet tool install ilspycmd --version 10.1.0.8386 --tool-path "$tmp/tools" >&2
    python3 fetch/composition/streaming.py "$tmp" "$sdk" "$core" "$1"
    exit
fi
if [ "${1:-}" = "--recompose" ] || [ "${1:-}" = "--ranges" ] || [ "${1:-}" = "--views" ]; then
    python3 fetch/composition/recompose.py "$tmp" "$sdk" "$core" "$1"
    exit
fi
if [ "${1:-}" = "--assumptions" ]; then
    python3 fetch/composition/assumptions.py "$tmp" "$sdk" "$core"
    exit
fi
python3 fetch/composition/run.py "$tmp" "$sdk" "$core" "$@"
