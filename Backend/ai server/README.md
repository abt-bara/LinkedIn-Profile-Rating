# LinkedIn Profile Evaluator — AI Server

FastAPI + RAG (ChromaDB) + Local Ollama LLM service for evaluating LinkedIn profile PDFs (and optional profile/cover screenshots).

Integrated into the repository at `Backend/ai server/` and automatically uses port **`8000`** from `Backend/shared/config/config.json`.

---

## Quick Start

### 1. Make sure Ollama is running and has a model

```powershell
ollama serve
ollama pull llama3.1
```

_(Optional — for custom JSON system-prompt tuning, create the custom model from `Modelfile`:)_
```powershell
ollama create linkedin-evaluator -f Modelfile
```
_(If `linkedin-evaluator` is configured in `.env` and not pulled, the server automatically falls back to `llama3.1` or another installed Ollama text model.)_

_(Optional — for profile photo / cover evaluation:)_
```powershell
ollama pull qwen2.5vl:7b
```

### 2. Install Python dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Configure `.env` (optional)

Copy `.env.example` to `.env` if you want custom settings (defaults work out of the box):

```powershell
copy .env.example .env
```

### 4. Start the AI server

```powershell
python server.py
```
(Or `python run_server.py` — both build the ChromaDB knowledge base automatically on first launch and start listening on `http://localhost:8000`.)

Verify:
- Health: `GET http://localhost:8000/health`
- Swagger UI: `http://localhost:8000/docs`
- Gateway endpoint: `POST http://localhost:8000/analyze`
