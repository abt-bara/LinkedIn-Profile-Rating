# AI Integration — Branch `ai-integration`

> This branch connects the RAG + Local Ollama AI evaluator inside `Backend/ai server/` to the full LinkedIn Profile Rating application and configures it for **10 concurrent users + online access via Cloudflare Tunnel**.

---

## Hardware Deployment Architecture (Recommended)

You have two PCs:
- **Laptop (`16 GB RAM`, `RTX 3050 4 GB VRAM`)** — strong CPU + RAM, smaller VRAM
- **Desktop (`8 GB RAM`, `RTX 3050 8 GB VRAM`)** — smaller system RAM, 2× VRAM

### Option A — Hybrid Split (BEST quality + speed)
Put each machine where it is strongest:

1. **Desktop (8 GB VRAM) → AI Server ONLY (`Ollama` + `Backend/ai server` on port `8000`)**
   - `linkedin-evaluator` / `llama3.1` (~4.9 GB + ~1.5 GB KV cache = **~6.4 GB**) fits **100% inside the Desktop's 8 GB VRAM** (~15–25s per profile).
   - Running only Ollama + FastAPI uses very little system RAM (fits easily inside 8 GB RAM).
   - Set in Desktop's `Backend/ai server/.env`:
     ```ini
     OLLAMA_MODEL=linkedin-evaluator
     OLLAMA_VISION_MODEL=qwen2.5vl:7b
     OLLAMA_NUM_CTX=8192
     MAX_CONCURRENT_EVALS=1
     ```
   - Open Windows Firewall TCP port `8000` on the Desktop, then start:
     ```powershell
     cd "Backend\ai server"
     python server.py
     ```

2. **Laptop (16 GB RAM) → App + DB + Auth + Gateway + Frontend + Cloudflare Tunnel**
   - 16 GB RAM comfortably hosts Redis, SQLite `db-server` (WAL mode), Auth Server, Gateway, Vite Preview, and `cloudflared` for 10+ simultaneous users.
   - Set `AI_SERVER_URL=http://<DESKTOP_LAN_OR_TAILSCALE_IP>:8000` in `Backend/shared/.env`.
   - Run:
     ```powershell
     .\start_all.ps1 -RemoteAI "http://<DESKTOP_IP>:8000"
     ```

### Option B — Standalone on Laptop (everything on `D:\LinkedIn-Profile-Rating`)
When presenting at the forum with **only this laptop**:
- `Backend/ai server/.env` uses **`llama3.2`** (`2.0 GB`) + `OLLAMA_NUM_CTX=6144` + `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0` so the model runs fast on the 4 GB VRAM RTX 3050 instead of spilling onto slow CPU RAM.
- Run:
  ```powershell
  .\start_all.ps1
  ```

---

## What changed on `ai-integration`

| File | Change |
|---|---|
| `Backend/ai server/` | Full FastAPI + ChromaDB RAG + Ollama evaluator (`server.py`, `run_server.py`, `src/`, `knowledge_base/`, `requirements.txt`) |
| `Backend/ai server/src/llm_client.py` | Configurable `OLLAMA_NUM_CTX`, `OLLAMA_NUM_PREDICT`, `OLLAMA_KEEP_ALIVE` + automatic model fallback (`linkedin-evaluator` → `llama3.1` → `llama3.2`) |
| `Backend/db-server/server.py` | Enabled SQLite `WAL` mode + `30s` busy timeout so 10 concurrent users never hit DB lock errors |
| `Backend/gateway/routers/analysis.js` | Added `/api/analyze-async` (`202 Accepted`) + `/api/analyze-status/:jobId` polling to prevent Cloudflare's 100s timeout (`524`) when 10 users queue at once; added `AI_SERVER_URL` / `DB_SERVER_URL` env overrides |
| `Backend/gateway/server.js` | Raised `server.requestTimeout = 600_000` |
| `frontend/vite.config.ts` | Added `allowedHosts: true` (required for `*.trycloudflare.com`) + `600_000` ms `/api` proxy timeout |
| `frontend/src/services/httpClient.ts` | Updated `analyze()` to submit async jobs and poll `/api/analyze-status/:jobId` every 2.5s |
| `frontend/src/pages/ProfileCheckPage.tsx` | Objective selectors (`position_type`, `domain`, `level`) + live queue position / processing indicator |
| `start_all.ps1` | One-command launcher for Redis + Ollama + DB + Auth + Gateway + Frontend Preview + Cloudflare Tunnel |
