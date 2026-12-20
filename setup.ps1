[CmdletBinding()]
param(
    [string]$Python = "",
    [ValidateRange(0, 31)][int]$Camera = 0,
    [switch]$InstallOnly,
    [switch]$Candidate
)
$ErrorActionPreference = "Stop"
$base = Join-Path $env:LOCALAPPDATA "JARVIS"
$venv = Join-Path $base "venv"
if ($Candidate) { $venv = Join-Path $base "candidate\venv" }
$exe = Join-Path $venv "Scripts\python.exe"
$cameraFile = Join-Path $base "camera.txt"
if (!$PSBoundParameters.ContainsKey("Camera") -and (Test-Path -LiteralPath $cameraFile)) {
    $Camera = [int](Get-Content -LiteralPath $cameraFile -Raw)
}
if (!(Test-Path -LiteralPath $exe)) {
    if ($Python) {
        & $Python -m venv $venv
    } elseif (Get-Command py.exe -ErrorAction SilentlyContinue) {
        & py.exe -3.12 -m venv $venv
    } else {
        & python.exe -m venv $venv
    }
    if ($LASTEXITCODE) { throw "Install x64 Python 3.12 or pass -Python with its path." }
}
& $exe -I -m pip install --disable-pip-version-check $PSScriptRoot
if ($LASTEXITCODE) { throw "Package installation failed." }
& $exe -I -m jarvis_hands setup
if ($LASTEXITCODE) { throw "Hand detector setup failed." }
if (!$Candidate) { Set-Content -LiteralPath $cameraFile -Value $Camera -Encoding Ascii }
if (!$InstallOnly) {
    & $exe -I -m jarvis_hands demo --camera $Camera
    if ($LASTEXITCODE) { throw "Camera demo failed. Check camera access or try -Camera 1." }
}
