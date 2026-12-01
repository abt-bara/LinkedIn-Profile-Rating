<#
.SYNOPSIS
  Start the full LinkedIn Profile Rater stack + optional Cloudflare Tunnel on Windows.

.USAGE
  # Standalone (everything on this laptop):
  .\start_all.ps1

  # Hybrid Split (AI Server runs on your 8GB VRAM desktop, everything else on this laptop):
  .\start_all.ps1 -RemoteAI "http://192.168.1.50:8000"

  # Skip Cloudflare Tunnel (local LAN only):
  .\start_all.ps1 -NoTunnel
#>
param(
    [string]$RemoteAI = "",
    [switch]$NoTunnel
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Cloudflared = "D:\tools\cloudflared.exe"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " LinkedIn Profile Rater - Full Stack Launcher" -ForegroundColor Cyan
Write-Host "============================================================"

# 1. Start Redis inside Ubuntu WSL (kept open cleanly in background window)
Write-Host "[1/6] Ensuring Redis (6379) via WSL Ubuntu..."
Start-Process -FilePath "wsl.exe" -ArgumentList "-d","Ubuntu","-u","root","-e","bash","-c","service redis-server start; redis-cli ping; sleep infinity" -WindowStyle Minimized

# 2. Ollama + AI Server (either local or remote Desktop)
if ($RemoteAI -eq "") {
    Write-Host "[2/6] Starting local Ollama with 4GB VRAM optimizations (FlashAttn + q8_0 KV)..."
    $env:OLLAMA_FLASH_ATTENTION = "1"
    $env:OLLAMA_KV_CACHE_TYPE = "q8_0"
    $env:OLLAMA_KEEP_ALIVE = "30m"
    Start-Process -FilePath "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Minimized -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2

    Write-Host "[3/6] Starting local AI Server (port 8000)..."
    Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory "$Root\Backend\ai server" -WindowStyle Minimized
    $env:AI_SERVER_URL = "http://localhost:8000"
} else {
    Write-Host "[2/6] Skipping local Ollama (using remote AI Server at $RemoteAI)"
    Write-Host "[3/6] Setting AI_SERVER_URL=$RemoteAI"
    $env:AI_SERVER_URL = $RemoteAI
}

# 3. DB Server (SQLite, port 3003)
Write-Host "[4/6] Starting DB Server (port 3003)..."
Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory "$Root\Backend\db-server" -WindowStyle Minimized

# 4. Auth Server (port 3002) & Gateway (port 3001)
Write-Host "[5/6] Starting Auth Server (3002) and Gateway (3001)..."
Start-Process -FilePath "node" -ArgumentList "--env-file=../shared/.env","server.js" -WorkingDirectory "$Root\Backend\auth server" -WindowStyle Minimized
Start-Process -FilePath "node" -ArgumentList "--env-file=../shared/.env","server.js" -WorkingDirectory "$Root\Backend\gateway" -WindowStyle Minimized

# 5. Frontend production preview (port 4173)
Write-Host "[6/6] Starting Frontend Preview (port 4173)..."
Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npx vite preview --host --port 4173" -WorkingDirectory "$Root\frontend" -WindowStyle Minimized

Write-Host ""
Write-Host "Local UI:  http://localhost:4173" -ForegroundColor Green
Write-Host "Gateway:   http://localhost:3001/api-docs"
Write-Host "AI Server: $($env:AI_SERVER_URL)/docs"
Write-Host ""

if (-not $NoTunnel -and (Test-Path $Cloudflared)) {
    Write-Host "Starting Cloudflare Quick Tunnel (copy the https://*.trycloudflare.com URL below)..." -ForegroundColor Yellow
    & $Cloudflared tunnel --url http://localhost:4173
}
