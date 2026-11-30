# AI Integration — Branch `ai-integration`

> **Who is this for?**  
> This branch wires the real AI evaluator (built by @elyes-temimi) into the existing
> LinkedIn Profile Rating stack. The gateway already called a stub at `localhost:8000`;
> this branch replaces that stub with a fully working local-LLM evaluation service.

---

## What changed

| File | Change |
|---|---|
| `Backend/gateway/routers/analysis.js` | Raised multer limit 5 MB → 15 MB; timeout 20 s → 300 s; forwards `position_type`, `domain`, `level`, `timeline` to AI server |
| `frontend/src/services/httpClient.ts` | Added `AnalysisObjective` type; `analyze()` now accepts and forwards objective fields |
| `frontend/src/pages/ProfileCheckPage.tsx` | Added domain / position / level selector UI above the upload button; AI wait notice during analysis |
| `frontend/src/App.css` | Styles for the new objective selectors and wait notice |

---

## How to run the full stack

### Prerequisites

- Node 18+ and npm (or pnpm)
- Python 3.10+
- [Ollama](https://ollama.com) installed and running (`ollama serve`)
- Models pulled:
  ```
  ollama pull llama3.1
  ollama pull qwen2.5vl:7b
  ```

---

### 1 — Start the AI server (Elyes's machine / the "server" PC)

```powershell
cd d:\linkedin_evaluator

# First run only: build the knowledge base
python build_kb.py

# First run only: create the custom Ollama model
ollama create linkedin-evaluator -f Modelfile

# Start the FastAPI server (stays running)
python run_server.py
```

The server listens on **http://localhost:8000**.

Default `.env` settings that matter:

```
OLLAMA_MODEL=linkedin-evaluator
OLLAMA_VISION_MODEL=qwen2.5vl:7b
MAX_CONCURRENT_EVALS=3
# API_KEY=changeme   ← uncomment to require X-API-Key header
```

---

### 2 — Start the gateway + auth + db services

```powershell
cd D:\LinkedIn-Profile-Rating\Backend

# Install deps (first time)
npm install

# Start all services (gateway :3001, auth :3002, db :3003, linkedin-oauth :3005)
npm run dev
```

The gateway calls `http://localhost:8000/analyze` (configured in
`Backend/gateway/config/config.json`).

---

### 3 — Start the frontend

```powershell
cd D:\LinkedIn-Profile-Rating\frontend
npm install
npm run dev
```

Frontend runs on **http://localhost:4173** (or the port Vite picks).

---

## API contract  (gateway → AI server)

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
  "analysis_result":             "{ … rich JSON string … }",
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

The gateway extracts `analysis_result` and returns it as `text/plain`.
The frontend's `AnalysisContent` component auto-parses it as JSON.

---

## Concurrency

`MAX_CONCURRENT_EVALS=3` in `.env` limits simultaneous LLM evaluations.
Extra requests queue and are served when a slot frees up — no crash, no timeout.

For the forum demo with 3–10 people:
- **GPU (8 GB VRAM)**: ~15–30 s per evaluation → 3 slots is fine
- **CPU only**: ~2–3 min per evaluation → tell users to wait

---

## Upgrading the LLM (when moving to the 8 GB GPU desktop)

```powershell
# Pull a quantised 8-B model that fits in 8 GB VRAM comfortably
ollama pull llama3.1:8b-instruct-q8_0

# Rebuild the custom model
# Edit Modelfile: change first line to `FROM llama3.1:8b-instruct-q8_0`
ollama create linkedin-evaluator -f d:\linkedin_evaluator\Modelfile

# Update .env
OLLAMA_MODEL=linkedin-evaluator
```

Expected evaluation time: **15–30 s** instead of 3 min.

---

## Notes for the friend doing frontend/backend

- The AI server **replaces** the stub at `localhost:8000` — no other backend change needed.
- The gateway already has a 5-minute timeout on the AI call (set in this branch).
- `analysis_result` is a JSON string, not a plain text string. The existing
  `AnalysisContent` component already handles this via `parseAnalysisValue()`.
- If you want to require an API key, set `API_KEY=your_secret` in
  `d:\linkedin_evaluator\.env` and add header `X-API-Key: your_secret` in
  `Backend/gateway/routers/analysis.js` when forwarding to the AI server.
