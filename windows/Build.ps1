[CmdletBinding()]
param([string]$InnoCompiler = "", [switch]$PortableOnly)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $envRoot = Join-Path $root ".venv"
    $python = Join-Path $envRoot "Scripts\python.exe"
    if (!(Test-Path -LiteralPath $python)) {
        & py.exe -3.12 -m venv $envRoot
        if ($LASTEXITCODE) { throw "Install 64-bit Python 3.12." }
    }
    & $python -I -m pip install . "pyinstaller==6.22.3"
    if ($LASTEXITCODE) { throw "Build environment setup failed." }
    & $python -I -m jarvis_hands setup
    if ($LASTEXITCODE) { throw "Detector startup failed." }
    & $python -I -m PyInstaller --clean --noconfirm windows\JARVIS.spec
    if ($LASTEXITCODE) { throw "Freezing JARVIS failed." }
    & ".\dist\JARVIS\JARVIS-Worker.exe" setup
    if ($LASTEXITCODE) { throw "Packaged model check failed." }
    $smoke = Start-Process -FilePath ".\dist\JARVIS\JARVIS.exe" -ArgumentList "--smoke" -Wait -PassThru
    if ($smoke.ExitCode -ne 0) { throw "Packaged desktop startup failed." }
    if (!$PortableOnly) {
        if (!$InnoCompiler) {
            $choices = @(
                (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
                (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
            )
            $InnoCompiler = $choices | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        }
        if (!$InnoCompiler) { throw "Install Inno Setup 6 or pass -InnoCompiler pointing to ISCC.exe." }
        & $InnoCompiler windows\JARVIS.iss
        if ($LASTEXITCODE) { throw "Installer compilation failed." }
    }
} finally { Pop-Location }
