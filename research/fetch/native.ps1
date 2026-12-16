# Run with PowerShell 7 on Windows x64.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
Push-Location $PSScriptRoot
try {
    $sdk = if ($env:DOTNET11) { $env:DOTNET11 } else { "dotnet" }
    if ((& $sdk --version) -notlike "11.*") { throw "Set DOTNET11 to a .NET 11 dotnet.exe" }
    & $sdk build Fetch.csproj -c Release -p:NativeClient=true -p:PublishAot=false -warnaserror
    & $sdk publish Fetch.csproj -c Release -p:NativeClient=true -r win-x64 -warnaserror
    $managed = (Resolve-Path "bin/Release/net11.0/plane-fetch.dll").Path
    $binary = (Resolve-Path "bin/Release/net11.0/win-x64/publish/plane-fetch.exe").Path
    Write-Output "Native executable $binary"
    Write-Output "Bytes $((Get-Item $binary).Length)"
    python check.py $sdk $managed
    python check.py $binary
    python compare.py $sdk $managed $binary
} finally {
    Pop-Location
}
