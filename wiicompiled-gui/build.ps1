# Native Windows build for WiiCompiled GUI (Tkinter + PyInstaller).
# Usage:  pwsh ./build.ps1            # single-file dist/windows/WiiCompiled-GUI.exe
#         pwsh ./build.ps1 -Onedir    # fast-start folder dist/windows-onedir/
param(
    [switch]$Onedir
)
$ErrorActionPreference = "Stop"
$env:PYTHONHASHSEED = "0"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Build = Join-Path $Root ".build"
$Dist = Join-Path $Root "dist"
$PyInstallerVersion = "6.22.3"
$Requirements = Join-Path $Root "packaging\requirements-build.txt"

python -c "import tkinter" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Tkinter is required (use the python.org Windows installer, which includes Tcl/Tk)."
}
$have = python -c "import PyInstaller; print(PyInstaller.__version__)" 2>$null
if ($LASTEXITCODE -ne 0 -or $have.Trim() -ne $PyInstallerVersion) {
    python -m pip install --quiet --disable-pip-version-check --upgrade pip
    python -m pip install --quiet --disable-pip-version-check -r $Requirements
}
$have = python -c "import PyInstaller; print(PyInstaller.__version__)"
if ($have.Trim() -ne $PyInstallerVersion) {
    throw "PyInstaller $PyInstallerVersion is required (found $($have.Trim()))."
}

$Excludes = @(
    "ssl", "_ssl", "_hashlib", "socket", "_socket", "http", "email", "ftplib",
    "urllib.request", "urllib.error", "urllib.response", "urllib.robotparser",
    "statistics", "fractions", "decimal", "_decimal", "_pydecimal",
    "unittest", "doctest", "pydoc"
)
$Common = @(
    "--noconfirm", "--clean", "--windowed", "--optimize", "2",
    "--name", "WiiCompiled-GUI"
)
foreach ($mod in $Excludes) { $Common += @("--exclude-module", $mod) }

if ($Onedir) {
    $OutDir = Join-Path $Dist "windows-onedir"
    $Work = Join-Path $Build "pyinstaller-windows-onedir"
    $Spec = Join-Path $Build "spec-windows-onedir"
    $Mode = "--onedir"
} else {
    $OutDir = Join-Path $Dist "windows"
    $Work = Join-Path $Build "pyinstaller-windows"
    $Spec = Join-Path $Build "spec-windows"
    $Mode = "--onefile"
}
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
python -m PyInstaller @Common $Mode "--distpath" $OutDir "--workpath" $Work "--specpath" $Spec (Join-Path $Root "wiicompiled_gui.py")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
if ($Onedir) {
    Write-Host "Built $(Join-Path $OutDir 'WiiCompiled-GUI\WiiCompiled-GUI.exe')"
} else {
    Write-Host "Built $(Join-Path $OutDir 'WiiCompiled-GUI.exe')"
}
