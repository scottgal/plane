#!/bin/sh
# Only locally inspected snapshots are allowed to enter this compilation.
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$1" "$tmp/response"
hash=$(shasum -a 256 "$tmp/response" | cut -d' ' -f1)
case "$hash" in
  0095d07ff7cd8d95a30ed3b58317afd1101a21323cb5e30e95b38a847cba785b|f180e4d852f6136d14abfb36297c9c1cabbf98505f29f25dfdbbad790e31e882|c4c56238ecfd8365d838ceeda6677dfb8f458ab45319a0387efed114f1cf5cc2|afe22477e330a4479a7fd0d1bbd8e6b45b8d97909166a0e1e8770cccbda55b69|cdc4e85edd421a8669a7faf94b5ab9768d7a939053df4ddcec07d2416daff09c) ;;
  *) echo "Unreviewed candidate. Inspect before adding its digest." >&2; exit 2 ;;
esac
cat > "$tmp/Verify.csproj" <<'PROJECT'
<Project Sdk="Microsoft.NET.Sdk">
  <PropertyGroup><OutputType>Exe</OutputType><TargetFramework>net10.0</TargetFramework><ImplicitUsings>enable</ImplicitUsings></PropertyGroup>
</Project>
PROJECT
{
    cat Checks.cs.txt
    echo 'static class Candidate {'
    sed '/^```/d' "$tmp/response"
    echo '}'
} > "$tmp/Program.cs"
dotnet run --project "$tmp/Verify.csproj" -c Release
