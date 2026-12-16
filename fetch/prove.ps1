# Run from PowerShell 7. DotNetProve 0.1.6 also needs a .NET 10 runtime.
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
$sdk = if ($env:DOTNET11) { $env:DOTNET11 } else { "dotnet" }
if ((& $sdk --version) -notlike "11.*") { throw "Expected .NET 11 SDK" }
$work = [System.IO.Directory]::CreateTempSubdirectory("plane-proof-").FullName
try {
    foreach ($file in "Fetch.csproj", "Program.cs", "Download.g.cs") {
        Copy-Item (Join-Path $PSScriptRoot $file) $work
    }
    Copy-Item "$PSScriptRoot/Proof.cs.txt" "$work/Proof.cs"
    & $sdk build "$work/Fetch.csproj" -c Release -p:NativeClient=true -p:PublishAot=false -warnaserror
    & $sdk tool install DotNetProve --version 0.1.6 --tool-path "$work/tools"
    $runtime = & $sdk --list-runtimes | Where-Object { $_ -match '^Microsoft.NETCore.App 11\.' } | Select-Object -Last 1
    if ($runtime -notmatch '^Microsoft\.NETCore\.App (11\.\S+) \[(.+)\]$') { throw "Missing .NET 11 runtime" }
    $core = Join-Path $Matches[2] $Matches[1] "System.Private.CoreLib.dll"
    Write-Output "Checking IL with $core"
    $tool = Get-ChildItem "$work/tools/dotnet-prove.*" -File | Where-Object { $_.Extension -in ".cmd", ".exe" } | Select-Object -First 1
    $report = & $tool.FullName "$work/bin/Release/net11.0/plane-fetch.dll" --corelib $core --report json | ConvertFrom-Json
    $checks = @($report.checks | Where-Object { $_.signature -like 'Proof::*' })
    $expected = 'Step','IncompleteNeverPublishes','CorruptionNeverPublishes','LengthAndLimit'
    if (($checks.Count -ne 4) -or (Compare-Object $expected $checks.method) -or ($checks.status -ne 'proved')) {
        throw "Missing or unsuccessful proof"
    }
    $checks | Select-Object method,status
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force
}
