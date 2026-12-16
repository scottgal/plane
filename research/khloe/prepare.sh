# Shared by the replay and benchmark runners, from the Plane root.
dotnet build khloe -v quiet
python3 khloe/project_reader.py > "$tmp/Projection.cs"
hash=$(shasum -a 256 "$tmp/Projection.cs" | cut -d' ' -f1)
if [ "$hash" != 59f80c56ac751c2caebe4a69cfb6c9862c887a7dfc8fbb55b10e2ccbac8af286 ]; then
    echo 'Projection changed. Review it before execution.' >&2
    exit 2
fi
python3 khloe/project_reader.py original > "$tmp/Original.cs"
if [ "$(shasum -a 256 "$tmp/Original.cs" | cut -d' ' -f1)" != 9bc86fe0b7a2b545b24d338c2de8ffe0023ca2896b55aa280eb85ace1b1832ea ]; then
    echo 'Original control changed.' >&2
    exit 2
fi
