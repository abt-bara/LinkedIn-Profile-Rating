# AI Integration — Branch `ai-integration`

> **Who is this for?**  
> This branch wires the real AI evaluator (`d:\linkedin_evaluator`) into the existing
> LinkedIn Profile Rating stack. The gateway already called `localhost:8000/analyze`;
> this branch updates timeouts, forwards the student's target objective, and adds objective selectors in the UI.

---

## What changed

| File | Change |
|---|---|
| `Backend/ai server/` | Full FastAPI + RAG + local Ollama evaluator replacing the `5admbrk.py` stub (`server.py`, `run_server.py`, `src/`, `knowledge_base/`, `requirements.txt`) |
| `Backend/gateway/routers/analysis.js` | Raised multer limit & error text (15 MB); timeout `20 s -> 600 s` (10 min for CPU testing); forwards `position_type`, `domain`, `level`, `timeline` to AI server |
| `Backend/gateway/server.js` | Set `server.requestTimeout = 600_000` so Node doesn't close long CPU AI requests at 5 min |
| `frontend/vite.config.ts` | Set `/api` proxy `timeout` and `proxyTimeout` to `600_000` ms |
| `frontend/src/services/httpClient.ts` | Added `AnalysisObjective` type; `analyze()` now accepts and forwards objective fields |
| `frontend/src/pages/ProfileCheckPage.tsx` | Added domain / position / level selector UI above the upload button; AI wait notice during analysis |
| `frontend/src/App.css` | Styles for the new objective selectors and wait notice |

---

## How to run the full stack locally

### Prerequisites

- **Node 18+** and `npm`
- **Python 3.10+** (with `python-dotenv` for `db-server`)
- **Redis** running on `127.0.0.1:6379` (required by `Backend/auth server`)
- **[Ollama](https://ollama.com)** running (`ollama serve`) with:
  ```powershell
  ollama pull llama3.1
  ollama pull qwen2.5vl:7b
  ```
- **`Backend/shared/.env`** configured (copy from `Backend/shared/.env.example` and add `DB_SERVICE_TOKEN` + `AUTH_INTERNAL_TOKEN`):
  ```env
  LINKEDIN_CLIENT_ID=your-linkedin-client-id
  LINKEDIN_CLIENT_SECRET=your-linkedin-client-secret
  LINKEDIN_REDIRECT_URI=http://localhost:4173/api/signin/callback
  AUTH_INTERNAL_TOKEN=replace-with-a-shared-secret
  DB_SERVICE_TOKEN=replace-with-another-shared-secret
  ```

---

### 1 — Start Redis (port `6379`)

Via WSL Ubuntu / Docker / native Redis:

```powershell
# Example with WSL:
wsl -d Ubuntu -u root -e service redis-server start
```

---

### 2 — Start the AI server (port `8000`)

```powershell
cd "Backend\ai server"

# First time only: install dependencies
python -m pip install -r requirements.txt

# Start the FastAPI server (auto-builds the RAG knowledge base on first launch)
python server.py
```

The AI server listens on **`http://localhost:8000`**.
It reads port `8000` from `Backend/shared/config/config.json` and automatically uses `linkedin-evaluator` (if created from `Modelfile`) or falls back to `llama3.1`.

---

### 3 — Start the DB server (port `3003`)

```powershell
cd Backend\db-server
python server.py
```

---

### 4 — Start the Auth server (port `3002`)

```powershell
cd "Backend\auth server"
npm install   # first time
npm run dev
```

---

### 5 — Start the Gateway (port `3001`)

```powershell
cd Backend\gateway
npm install   # first time
npm run dev
```

_(Optional — only needed if testing LinkedIn OAuth sign-up: run `node --env-file=../shared/.env server.js` inside `Backend/linkedIn-auth-server` with Express installed or `NODE_PATH` pointing to `../gateway/node_modules`.)_

---

### 6 — Start the Frontend (port `4173`)

```powershell
cd frontend
npm install   # first time
npm run dev
```

Open **`http://localhost:4173`** in your browser.

---

## API contract (gateway → AI server)

```
POST http://localhost:8000/analyze
Content-Type: multipart/form-data

Fields:
  file          (PDF, required)   LinkedIn profile PDF export
  position_type (string)          PFE | Internship | Summer | Part-time | Full-time
  domain        (string)          AI | Data | Web | Network | Cybersecurity | DevOps
  level         (string)          Licence 1-3 | Master 1-2 | Doctorat
  timeline      (string, opt)     e.g. "2025"
```

Response (JSON):

```json
{
  "analysis_result":             "{ ... rich JSON string ... }",
  "completeness":                72,
  "content_quality":             58,
  "keyword_and_role_relevance":  64,
  "career_trajectory":           45,
  "skills_depth":                60,
  "social_proof":                20,
  "network":                     60,
  "activity":                    25
}
```

The gateway stores all 8 scores + `analysis_result` in `db-server` and returns `analysis_result` as `text/plain`.
The frontend's `AnalysisContent` component auto-parses it as JSON.

---

## Concurrency & Hardware Tuning

- `MAX_CONCURRENT_EVALS=3` in `Backend/ai server/.env` bounds simultaneous LLM evaluations via an asyncio semaphore; extra requests queue cleanly instead of crashing Ollama.
- **GPU (8 GB VRAM desktop)**: pull `llama3.1` (Q4/Q8 fits in 8 GB) → ~15–30 s per evaluation.
- **CPU only**: ~3–5 min per evaluation; all gateway/Vite timeouts are set to 10 minutes (`600_000` ms) to accommodate CPU testing.
