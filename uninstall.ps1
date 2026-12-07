<#
 Removes the VentureFactory.AI Content Engine from this PC: the folder and the models it downloaded (only those; models you
 pulled yourself are kept). Add -WithOllama to also remove Ollama and ALL its models.
 One paste:  irm https://raw.githubusercontent.com/JAYNILiiits/venturefactoryai-content-engine/main/uninstall.ps1 | iex
 Or inside the folder:  .\uninstall.ps1 [-Yes] [-WithOllama]
#>
param([switch]$Yes, [switch]$WithOllama)
$ErrorActionPreference = "SilentlyContinue"
$dir = if ($PSScriptRoot -and (Test-Path (Join-Path $PSScriptRoot "content_engine.py"))) { $PSScriptRoot } else { Join-Path $HOME "venturefactoryai-content-engine" }
$pulled = @(); $pf = Join-Path $dir "state\pulled.json"
if (Test-Path $pf) { $pulled = @(Get-Content $pf -Raw | ConvertFrom-Json) }
Write-Host "This will delete:" -ForegroundColor Yellow
Write-Host "  - the folder $dir (including generated output in out\)"
Write-Host ("  - models this tool downloaded: " + $(if ($pulled.Count) { $pulled -join ", " } else { "none recorded" }))
if ($WithOllama) { Write-Host "  - Ollama itself and EVERYTHING in $HOME\.ollama (all models, including ones for other projects)" -ForegroundColor Red }
if (-not $Yes) { if ((Read-Host "Type YES to continue") -ne "YES") { Write-Host "Cancelled."; return } }
Set-Location $HOME
if ((Get-Command ollama) -and $pulled.Count) {
    if (-not (Invoke-RestMethod http://127.0.0.1:11434/api/tags -TimeoutSec 2)) { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep -Seconds 4 }
    foreach ($m in $pulled) { ollama rm $m }
}
Remove-Item -Recurse -Force $dir
if ($WithOllama) {
    Get-Process ollama*, "ollama app" | Stop-Process -Force
    winget uninstall -e --id Ollama.Ollama
    Remove-Item -Recurse -Force "$HOME\.ollama"
}
Write-Host "`nRemoved. Storage is free again." -ForegroundColor Green
