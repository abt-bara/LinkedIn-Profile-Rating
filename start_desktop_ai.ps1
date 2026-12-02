<#
.SYNOPSIS
  Start ONLY Ollama + the AI Server on the Desktop (8GB VRAM RTX 3050, 8GB RAM).
  Run this on your desktop PC, then point your laptop's start_all.ps1 -RemoteAI to it.
#>
param(
    [switch]$ExposeTunnel
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$AiDir = Join-Path $Root "Backend\ai server"

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host " Desktop AI Server Launcher (8GB VRAM GPU mode)" -ForegroundColor Cyan
Write-Host "============================================================"

# 0. Install Python dependencies & build ChromaDB KB on first run
Push-Location $AiDir
python -c "import fastapi, chromadb, ollama, pdfplumber, aiofiles, httpx, uvicorn, dotenv" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[0/4] Installing AI server Python dependencies..."
    python -m pip install -r requirements.txt
}
if (-not (Test-Path (Join-Path $AiDir "data\chroma_db"))) {
    Write-Host "[0/4] Building RAG knowledge base (ChromaDB)..."
    python build_kb.py
}
Pop-Location

# 1. Start Ollama with Flash Attention + q8_0 KV cache (saves VRAM, stays hot)
$env:OLLAMA_FLASH_ATTENTION = "1"
$env:OLLAMA_KV_CACHE_TYPE = "q8_0"
$env:OLLAMA_KEEP_ALIVE = "30m"
$env:OLLAMA_HOST = "127.0.0.1:11434"

Write-Host "[1/4] Ensuring Ollama is running..."
Start-Process -FilePath "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -ArgumentList "serve" -WindowStyle Minimized -ErrorAction SilentlyContinue
Start-Sleep -Seconds 3

# 2. Ensure Desktop .env exists targeting qwen2.5:7b (~4.7GB, strong JSON + multilingual, fits in 8GB VRAM)
$EnvFile = Join-Path $AiDir ".env"
if (-not (Test-Path $EnvFile)) {
    Write-Host "[2/4] Creating Desktop .env (qwen2.5:7b + num_ctx=8192)..."
    @"
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5:7b
OLLAMA_VISION_MODEL=qwen2.5vl:3b
OLLAMA_HOST=http://localhost:11434
OLLAMA_NUM_CTX=8192
OLLAMA_NUM_PREDICT=2500
OLLAMA_KEEP_ALIVE=30m
MAX_CONCURRENT_EVALS=1
API_KEY=
"@ | Set-Content -Path $EnvFile -Encoding UTF8
} else {
    Write-Host "[2/4] Using existing $EnvFile"
}

# Print local LAN IP(s) so you know what URL to pass to the laptop
Write-Host ""
Write-Host "Your Desktop LAN IPv4 address(es) (if laptop is on the same Wi-Fi):" -ForegroundColor Green
Get-NetIPAddress -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    ForEach-Object { Write-Host "  http://$($_.IPAddress):8000" -ForegroundColor Yellow }
Write-Host ""
Write-Host "Note (same Wi-Fi only): If laptop cannot reach port 8000, run PowerShell as Admin once:" -ForegroundColor Gray
Write-Host '  New-NetFirewallRule -DisplayName "LinkedIn AI Server 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow'
Write-Host ""

$Cloudflared = @(
    "$Root\cloudflared.exe",
    "$Root\tools\cloudflared.exe",
    "C:\tools\cloudflared.exe",
    "D:\tools\cloudflared.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Cloudflared) {
    $Cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1)
}

if ($ExposeTunnel) {
    Write-Host "[3/4] Starting AI Server (0.0.0.0:8000) in minimized window..." -ForegroundColor Cyan
    Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory $AiDir -WindowStyle Minimized
    Start-Sleep -Seconds 3
    if (-not $Cloudflared) {
        New-Item -ItemType Directory -Path "C:\tools" -Force | Out-Null
        $Cloudflared = "C:\tools\cloudflared.exe"
        Write-Host "Downloading cloudflared.exe to $Cloudflared..." -ForegroundColor Yellow
        curl.exe -L "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -o $Cloudflared
        if (-not (Test-Path $Cloudflared)) {
            Write-Host "Failed to download cloudflared.exe to $Cloudflared!" -ForegroundColor Red
            exit 1
        }
    }
    Write-Host "[4/4] Starting Cloudflare Tunnel for AI port 8000 (share the https://*.trycloudflare.com URL)..." -ForegroundColor Yellow
    & $Cloudflared tunnel --url http://localhost:8000 --no-autoupdate
} else {
    Write-Host "[3/4] Starting AI Server on 0.0.0.0:8000..." -ForegroundColor Cyan
    Set-Location $AiDir
    python server.py
}
