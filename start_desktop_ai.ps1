<#
.SYNOPSIS
  Start ONLY Ollama + the AI Server on the Desktop (8GB VRAM RTX 3050, 8GB RAM).
  Run this on your desktop PC, then run .\start_all.ps1 -RemoteAI "http://<DESKTOP_IP>:8000" on your laptop.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$AiDir = Join-Path $Root "Backend\ai server"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Desktop AI Server Launcher (8GB VRAM GPU mode)" -ForegroundColor Cyan
Write-Host "============================================================"

# 1. Start Ollama with Flash Attention + q8_0 KV cache (saves VRAM, stays hot)
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_KV_CACHE_TYPE = "q8_0"
$env:OLLAMA_KEEP_ALIVE = "30m"
$env:OLLAMA_HOST = "127.0.0.1:11434"

Write-Host "[1/3] Ensuring Ollama is running..."
Start-Process -FilePath "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Minimized -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

# 2. Ensure Desktop .env exists targeting linkedin-evaluator (fallback to llama3.1 automatically)
$EnvFile = Join-Path $AiDir ".env"
if (-not (Test-Path $EnvFile)) {
    Write-Host "[2/3] Creating Desktop .env (linkedin-evaluator + num_ctx=8192)..."
    @"
LLM_PROVIDER=ollama
OLLAMA_MODEL=linkedin-evaluator
OLLAMA_VISION_MODEL=qwen2.5vl:7b
OLLAMA_HOST=http://localhost:11434
OLLAMA_NUM_CTX=8192
OLLAMA_NUM_PREDICT=2500
OLLAMA_KEEP_ALIVE=30m
MAX_CONCURRENT_EVALS=1
API_KEY=
"@ | Set-Content -Path $EnvFile -Encoding UTF8
} else {
    Write-Host "[2/3] Using existing $EnvFile"
}

# Print local LAN IP(s) so you know what URL to pass to the laptop
Write-Host ""
Write-Host "Your Desktop IPv4 address(es) (pass one to laptop's -RemoteAI):" -ForegroundColor Green
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    ForEach-Object { Write-Host "  http://$($_.IPAddress):8000" -ForegroundColor Yellow }
Write-Host ""
Write-Host "Note: If laptop cannot reach port 8000, run PowerShell as Admin once on Desktop:" -ForegroundColor Gray
Write-Host '  New-NetFirewallRule -DisplayName "LinkedIn AI Server 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow'
Write-Host ""

Write-Host "[3/3] Starting AI Server on 0.0.0.0:8000..." -ForegroundColor Cyan
Set-Location $AiDir
python server.py
