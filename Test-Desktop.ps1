[CmdletBinding()]
param(
    [ValidateSet('guided','idle','soak')][string]$Mode = 'guided',
    [ValidateRange(0,31)][int]$Camera,
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
$base = Join-Path $env:LOCALAPPDATA "JARVIS"
$python = Join-Path $base "candidate\venv\Scripts\python.exe"
$report = Join-Path $base ("desktop-{0}-{1}.json" -f $Mode,(Get-Date -Format 'yyyyMMdd-HHmmss'))
$arguments = @()
if ($PSBoundParameters.ContainsKey('Camera')) { $arguments += @('--camera',"$Camera") }
if (!$SkipInstall) {
    & (Join-Path $PSScriptRoot 'setup.ps1') -Candidate -InstallOnly
    if ($LASTEXITCODE) { throw 'Candidate setup failed.' }
}
if (!(Test-Path -LiteralPath $python)) { throw 'Run Test-Desktop.ps1 without -SkipInstall first.' }
& $python -I -m pip check
if ($LASTEXITCODE) { throw 'Package dependency check failed.' }
& $python -I -m unittest discover -s (Join-Path $PSScriptRoot "tests")
if ($LASTEXITCODE) { throw 'Local tests failed. Keep the current build installed.' }
& $python -I -m jarvis_hands.desk --smoke
if ($LASTEXITCODE) { throw 'Window startup check failed.' }
Write-Host "Report will be saved to $report"
& $python -I -m jarvis_hands.desk --qualify $Mode --report $report @arguments
if ($LASTEXITCODE) { throw "JARVIS exited with code $LASTEXITCODE." }
if (!(Test-Path -LiteralPath $report)) { throw 'No desktop report was produced.' }
Get-Content -LiteralPath $report -Raw | ConvertFrom-Json | Select-Object -Property * -ExcludeProperty @('trials','modes') | Format-List
Write-Host "Report saved to $report"
