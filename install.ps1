# One-paste installer for Windows: installs Python and Ollama if missing, downloads the Content Engine, picks a model for this PC.
#   irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/install.ps1 | iex
$ErrorActionPreference = "Stop"
$dir = Join-Path $env:USERPROFILE "venturefactoryai-content-engine"
$zip = Join-Path $env:TEMP "vfce.zip"
$tmp = Join-Path $env:TEMP "vfce_unpack"
$restart = $false
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Python 3.12..."
    winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
    $restart = $true
}
if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Installing Ollama (runs the language model on this PC)..."
    winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements
    $restart = $true
}
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    Write-Host "Installing ffmpeg (used only to assemble video)..."
    winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
    $restart = $true
}
if ($restart) {
    Write-Host "`nInstalled. Close this window, open a new PowerShell and paste the same command again."
    return
}
Write-Host "Downloading the Content Engine..."
Invoke-WebRequest "https://github.com/JAYNILiiits/venturefactoryai-content-engine/archive/refs/heads/main.zip" -OutFile $zip
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive $zip $tmp -Force
New-Item -ItemType Directory -Force -Path $dir | Out-Null
Copy-Item (Join-Path $tmp "venturefactoryai-content-engine-main\*") $dir -Recurse -Force
Set-Location $dir
Write-Host "Opening the dashboard in your browser. Choose a model there; nothing downloads until you press Download."
Write-Host "`nInstalled in $dir"
Write-Host 'Later:  cd $HOME\venturefactoryai-content-engine ; .\dashboard.bat'
python -m pip install --quiet --user pillow numpy imageio-ffmpeg pypdf
python dashboard.py
