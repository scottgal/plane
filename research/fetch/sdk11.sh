# Source from Plane's root. Do not change the SDK for the other experiments.
sdk=${DOTNET11:-dotnet}
if [ -z "${DOTNET11:-}" ] && [ -x "$HOME/.dotnet/dotnet" ]; then
    case "$("$HOME/.dotnet/dotnet" --version)" in 11.*) sdk="$HOME/.dotnet/dotnet";; esac
fi
case "$("$sdk" --version)" in
    11.*) ;;
    *) echo 'Set DOTNET11 to a dotnet executable with the .NET 11 SDK.' >&2; exit 1 ;;
esac
