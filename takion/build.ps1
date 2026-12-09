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
# Read-only quote probe for a real account: separate DLL, refused if it could trade or connect.
$probe = Join-Path $PSScriptRoot 'quote_probe'
python (Join-Path $probe 'verify_readonly.py')
if ($LASTEXITCODE -ne 0) { throw 'quote probe source check failed' }
& $msbuild (Join-Path $probe 'TakionQuoteProbe.vcxproj') /p:Configuration=Release /p:Platform=x64 /verbosity:minimal /nologo
if ($LASTEXITCODE -ne 0) { throw 'quote probe build failed' }
$runtime = if ($env:TAKION_RUNTIME) { $env:TAKION_RUNTIME } else { Join-Path $env:USERPROFILE 'Downloads\Takion2015_1_0_8_129_x64' }
$probeDll = Join-Path $probe 'bin\TakionQuoteProbe.dll'
python (Join-Path $probe 'verify_readonly.py') $probeDll $runtime
if ($LASTEXITCODE -ne 0) { Remove-Item $probeDll; throw 'quote probe import check failed; DLL removed' }
# Read-only monitor (quotes, size limits, positions): same gate idea; refused if it could trade or connect.
$monitor = Join-Path $PSScriptRoot 'monitor'
python (Join-Path $monitor 'verify_monitor.py')
if ($LASTEXITCODE -ne 0) { throw 'monitor source check failed' }
& $msbuild (Join-Path $monitor 'TakionMonitor.vcxproj') /p:Configuration=Release /p:Platform=x64 /verbosity:minimal /nologo
if ($LASTEXITCODE -ne 0) { throw 'monitor build failed' }
$monitorDll = Join-Path $monitor 'bin\TakionMonitor.dll'
python (Join-Path $monitor 'verify_monitor.py') $monitorDll $runtime
if ($LASTEXITCODE -ne 0) { Remove-Item $monitorDll; throw 'monitor import check failed; DLL removed' }
# Read-only destinations report (destinations, routings, mnemonic flags): own gate; refused if it could trade or connect.
$dest = Join-Path $PSScriptRoot 'destinations'
python (Join-Path $dest 'verify_destinations.py')
if ($LASTEXITCODE -ne 0) { throw 'destinations source check failed' }
& $msbuild (Join-Path $dest 'TakionDestinations.vcxproj') /p:Configuration=Release /p:Platform=x64 /verbosity:minimal /nologo
if ($LASTEXITCODE -ne 0) { throw 'destinations build failed' }
$destDll = Join-Path $dest 'bin\TakionDestinations.dll'
python (Join-Path $dest 'verify_destinations.py') $destDll $runtime
if ($LASTEXITCODE -ne 0) { Remove-Item $destDll; throw 'destinations import check failed; DLL removed' }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
foreach ($component in @('connector','server_stub')) {
    $outputDirectory = Join-Path $PSScriptRoot "$component\bin"
    New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
    $output = Join-Path $outputDirectory "$component.exe"
    & $compiler /nologo /target:exe /platform:x64 /optimize+ /reference:System.Web.Extensions.dll "/out:$output" (Join-Path $PSScriptRoot 'connector\Shared.cs') (Join-Path $PSScriptRoot "$component\Program.cs")
    if ($LASTEXITCODE -ne 0) { throw "$component build failed" }
}
Write-Host 'Built DLL, connector and stub. Nothing loaded or started.'
