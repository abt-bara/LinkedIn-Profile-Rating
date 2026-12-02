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

# Locate cloudflared.exe (C:\tools, D:\tools, repo, or PATH)
$Cloudflared = @(
    "$Root\cloudflared.exe",
    "$Root\tools\cloudflared.exe",
    "C:\tools\cloudflared.exe",
    "D:\tools\cloudflared.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Cloudflared) {
    $Cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1)
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " LinkedIn Profile Rater - Full Stack Launcher" -ForegroundColor Cyan
Write-Host "============================================================"

# 0. Ensure Node dependencies & frontend dist/ exist
foreach ($dir in @("$Root\Backend\auth server", "$Root\Backend\gateway", "$Root\Backend\linkedIn-auth-server", "$Root\frontend")) {
    if ((Test-Path (Join-Path $dir "package.json")) -and (-not (Test-Path (Join-Path $dir "node_modules")))) {
        Write-Host "Installing npm dependencies in $dir..."
        Push-Location $dir; npm install; Pop-Location
    }
}
if (-not (Test-Path "$Root\frontend\dist")) {
    Write-Host "Building frontend production bundle..."
    Push-Location "$Root\frontend"; npm run build; Pop-Location
}

# 1. Start Redis inside Ubuntu WSL (kept open cleanly in minimized window)
Write-Host "[1/6] Ensuring Redis (6379) via WSL Ubuntu..."
Start-Process -FilePath "wsl.exe" -ArgumentList "-d","Ubuntu","-u","root","-e","bash","-c","service redis-server start; redis-cli ping; sleep infinity" -WindowStyle Minimized

# 2. Ollama + AI Server (either local or remote Desktop)
if ($RemoteAI -eq "") {
    Write-Host "[2/6] Starting local Ollama with 4GB VRAM optimizations (FlashAttn + q8_0 KV)..."
    $env:OLLAMA_FLASH_ATTENTION = "1"
    $env:OLLAMA_KV_CACHE_TYPE = "q8_0"
    $env:OLLAMA_KEEP_ALIVE = "30m"
    $ollamaExe = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    if (Test-Path $ollamaExe) {
        Start-Process -FilePath $ollamaExe -ArgumentList "serve" -WindowStyle Minimized -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2

    Write-Host "[3/6] Starting local AI Server (port 8000)..."
    Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory "$Root\Backend\ai server" -WindowStyle Minimized
    $env:AI_SERVER_URL = "http://localhost:8000"
} else {
    Write-Host "[2/6] Skipping local Ollama (using remote AI Server at $RemoteAI)"
    Write-Host "[3/6] Setting AI_SERVER_URL=$RemoteAI"
    $env:AI_SERVER_URL = $RemoteAI
}

# 3. DB Server (SQLite WAL, port 3003)
Write-Host "[4/6] Starting DB Server (port 3003)..."
Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory "$Root\Backend\db-server" -WindowStyle Minimized

# 4. Auth Server (port 3002), LinkedIn Auth Server (port 3005) & Gateway (port 3001)
Write-Host "[5/6] Starting Auth Server (3002) and Gateway (3001)..."
Start-Process -FilePath "node" -ArgumentList "--env-file=../shared/.env","server.js" -WorkingDirectory "$Root\Backend\auth server" -WindowStyle Minimized
if ((Test-Path "$Root\Backend\linkedIn-auth-server\package.json") -and (Test-Path "$Root\Backend\linkedIn-auth-server\node_modules")) {
    $envText = if (Test-Path "$Root\Backend\shared\.env") { Get-Content "$Root\Backend\shared\.env" -Raw } else { "" }
    if ($envText -match "(?m)^LINKEDIN_CLIENT_ID=\S+" -and $envText -match "(?m)^LINKEDIN_CLIENT_SECRET=\S+") {
        Write-Host "      Starting LinkedIn Auth Server (3005)..."
        Start-Process -FilePath "node" -ArgumentList "--env-file=../shared/.env","server.js" -WorkingDirectory "$Root\Backend\linkedIn-auth-server" -WindowStyle Minimized
    } else {
        Write-Host "      Skipping LinkedIn Auth Server (3005): set LINKEDIN_CLIENT_ID/SECRET in Backend\shared\.env to enable OAuth." -ForegroundColor Yellow
    }
}
Start-Process -FilePath "node" -ArgumentList "--env-file=../shared/.env","server.js" -WorkingDirectory "$Root\Backend\gateway" -WindowStyle Minimized

# 5. Frontend production preview (port 4173)
Write-Host "[6/6] Starting Frontend Preview (port 4173)..."
Start-Process -FilePath "cmd.exe" -ArgumentList "/c","npx vite preview --host --port 4173" -WorkingDirectory "$Root\frontend" -WindowStyle Minimized

Write-Host ""
Write-Host "Local UI:  http://localhost:4173" -ForegroundColor Green
Write-Host "Gateway:   http://localhost:3001/api-docs"
Write-Host "AI Server: $($env:AI_SERVER_URL)/docs"
Write-Host ""

if (-not $NoTunnel) {
    if ($Cloudflared -and (Test-Path $Cloudflared)) {
        Write-Host "Starting Cloudflare Quick Tunnel (share the https://*.trycloudflare.com URL below)..." -ForegroundColor Yellow
        & $Cloudflared tunnel --url http://localhost:4173
    } else {
        Write-Host "cloudflared not found on PATH, C:\tools, or D:\tools — run with -NoTunnel or install cloudflared." -ForegroundColor Yellow
    }
}
