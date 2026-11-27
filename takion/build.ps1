$ErrorActionPreference = 'Stop'
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$installation = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $installation) { throw 'Visual Studio C++ installation not found' }
$msbuild = Join-Path $installation 'MSBuild\Current\Bin\MSBuild.exe'
# Offline quote-rule tests first: a failing rule stops the build.
$vcvars = Join-Path $installation 'VC\Auxiliary\Build\vcvars64.bat'
& (Join-Path $PSScriptRoot 'tests\run_quote_tests.cmd') $vcvars
if ($LASTEXITCODE -ne 0) { throw 'quote rule tests failed' }
& $msbuild (Join-Path $PSScriptRoot 'dll_bridge\TakionBridge.vcxproj') /p:Configuration=Release /p:Platform=x64 /verbosity:minimal /nologo
if ($LASTEXITCODE -ne 0) { throw 'DLL build failed' }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
foreach ($component in @('connector','server_stub')) {
    $outputDirectory = Join-Path $PSScriptRoot "$component\bin"
    New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
    $output = Join-Path $outputDirectory "$component.exe"
    & $compiler /nologo /target:exe /platform:x64 /optimize+ /reference:System.Web.Extensions.dll "/out:$output" (Join-Path $PSScriptRoot 'connector\Shared.cs') (Join-Path $PSScriptRoot "$component\Program.cs")
    if ($LASTEXITCODE -ne 0) { throw "$component build failed" }
}
Write-Host 'Built DLL, connector and stub. Nothing loaded or started.'
