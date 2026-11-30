# LinkedIn Evaluator — API Integration Guide
*For the frontend/backend developer (your friend)*

---

## Overview

The AI core runs as a **local FastAPI server** on the team's desktop machine (8GB GPU).  
Your friend calls it like any REST API — no AI knowledge needed.

**Base URL (on LAN):** `http://<desktop-ip>:8000`  
**Auth:** Optional `X-API-Key` header (configure in `.env`)

---

## Endpoints

### `GET /` — Welcome / Endpoint List
```http
GET http://192.168.1.X:8000/
```
Returns service info and list of endpoints. No auth needed.

---

### `GET /health` — Health Check
```http
GET http://192.168.1.X:8000/health
```
Returns:
```json
{
  "status": "ok",
  "version": "1.1.0",
  "llm": {
    "provider": "ollama",
    "text_model": "linkedin-evaluator",
    "vision_model": "qwen2.5vl:7b",
    "ollama_host": "http://localhost:11434"
  }
}
```
Use this to check the server is alive before submitting a job.

---

### `POST /evaluate` — Submit Profile (Async, Recommended)

Submit a LinkedIn PDF and optional screenshot. Returns a `job_id` immediately.  
Then poll `/status/{job_id}` every 3–5 seconds until `status == "done"`.

**Request (multipart/form-data):**

| Field | Type | Required | Description |
|---|---|---|---|
| `pdf` | File (.pdf) | ✅ | LinkedIn PDF export |
| `position_type` | String | ✅ | `PFE` \| `Internship` \| `Part-time` \| `Summer` \| `Full-time` |
| `domain` | String | ✅ | `AI` \| `Data` \| `Web` \| `Network` \| `Cybersecurity` \| `DevOps` |
| `level` | String | ✅ | `Licence 1` / `Licence 2` / `Licence 3` / `Master 1` / `Master 2` / `Doctorat` |
| `timeline` | String | ❌ | e.g. `"2025"` or `"Summer 2025"` |
| `photo` | File (image) | ❌ | Full-page LinkedIn screenshot (PNG/JPG) |
| `cover` | File (image) | ❌ | Cover banner screenshot (optional, separate from photo) |

**Example — JavaScript (fetch):**
```javascript
const formData = new FormData();
formData.append('pdf', pdfFile);           // File object from input
formData.append('photo', screenshotFile);  // optional
formData.append('position_type', 'PFE');
formData.append('domain', 'AI');
formData.append('level', 'Licence 3');
formData.append('timeline', '2025');

const response = await fetch('http://192.168.1.X:8000/evaluate', {
  method: 'POST',
  headers: { 'X-API-Key': 'your_key_here' },  // omit if no API key set
  body: formData,
});
const { job_id, poll_url } = await response.json();
```

**Response:**
```json
{
  "job_id": "abc123-...",
  "status": "queued",
  "poll_url": "/status/abc123-...",
  "message": "Queued. Max concurrent: 3. Poll /status/abc123-... every 3-5s."
}
```

---

### `GET /status/{job_id}` — Poll for Result

```javascript
const pollResult = async (jobId) => {
  while (true) {
    const res = await fetch(`http://192.168.1.X:8000/status/${jobId}`, {
      headers: { 'X-API-Key': 'your_key_here' }
    });
    const data = await res.json();

    if (data.status === 'done') return data.result;
    if (data.status === 'error') throw new Error(data.error);

    await new Promise(r => setTimeout(r, 4000)); // wait 4s
  }
};
```

**Response when done:**
```json
{
  "job_id": "abc123-...",
  "status": "done",
  "result": { /* full evaluation report — see schema below */ }
}
```

---

### `POST /evaluate/sync` — Synchronous (for testing only)

Same fields as `/evaluate`, but **waits** and returns the result directly.  
⚠️ HTTP timeout risk at ~200s — only use for quick local tests, not in production UI.

---

## Result Schema

```json
{
  "profile_name": "Elyes Temimi",
  "objective": {
    "position_type": "PFE",
    "domain": "AI",
    "level": "Licence 3",
    "timeline": "2025"
  },
  "overall_score": 20,
  "score_band": "Very Weak",
  "summary": "One paragraph overview...",

  "sections": {
    "headline": {
      "score": 30,
      "verdict": "needs_work",
      "current": "Computer Science Student | AI & Machine Learning Enthusiast | Python Developer",
      "issues": ["Uses 'Enthusiast' — weak keyword", "No PFE call-to-action"],
      "compliments": ["Has 3 pipe-separated segments"],
      "suggestion": "AI Engineering Student | Python · Deep Learning · CV | Seeking PFE 2025",
      "action": "Replace headline with the suggestion above"
    },
    "about":           { "score": 0,  "verdict": "critical", "issues": [...], "action": "..." },
    "experience":      { "score": 0,  "verdict": "critical", "issues": [...], "action": "..." },
    "education":       { "score": 50, "verdict": "needs_work", "issues": [...], "action": "..." },
    "skills":          { "score": 10, "verdict": "critical", "issues": [...], "action": "..." },
    "certifications":  { "score": 60, "verdict": "good", "issues": [...], "compliments": [...], "action": "..." },
    "projects":        { "score": 0,  "verdict": "critical", "issues": [...], "action": "..." },
    "recommendations": { "score": 0,  "verdict": "critical", "count": 0, "issues": [...], "action": "..." }
  },

  "coherence": {
    "score": 15,
    "verdict": "incoherent",
    "issues": ["'Video Editing' skill contradicts AI/ML objective"]
  },

  "top_3_priorities": [
    "1. Write About section: background + Python/ML/DL + PFE objective 2025",
    "2. Fix Skills: remove Video Editing, add Python, ML, Deep Learning, TensorFlow, scikit-learn, Computer Vision, Git",
    "3. Add 2 projects from GitHub (even academic) to both Projects and Experience sections"
  ],

  "domain_specific_feedback": "As an AI PFE candidate at ISI...",
  "positive_highlights": ["Good certifications (NVIDIA DLI, Computer Vision)"],

  "photo_evaluation": {
    "image_type": "profile_photo",
    "score": 65,
    "verdict": "acceptable",
    "issues": ["Casual white t-shirt — upgrade to dark shirt"],
    "compliments": ["Face clearly visible", "Clean white background", "Good lighting"],
    "action": "Retake with a dark/professional shirt"
  },

  "cover_evaluation": {
    "image_type": "cover_banner",
    "score": 5,
    "verdict": "unprofessional",
    "is_default_banner": true,
    "issues": ["Default LinkedIn grey/teal gradient — no custom content"],
    "action": "Create custom banner in Canva (1584x396px): name, role, top 3 skills, GitHub"
  }
}
```

---

## Verdict Values

| Verdict | Meaning |
|---|---|
| `critical` | Section is missing or broken — highest priority |
| `needs_work` | Present but significantly below standard |
| `average` | Acceptable but can improve |
| `good` | Well done, minor tweaks only |
| `excellent` | Recruiter-ready |

## Score Bands

| Score | Band |
|---|---|
| 0–19 | Very Weak |
| 20–39 | Weak |
| 40–59 | Average |
| 60–74 | Good |
| 75–89 | Strong |
| 90–100 | Excellent |

---

## Running the Server

On the AI desktop (once):
```powershell
cd d:\linkedin_evaluator
# Start Ollama (runs in background)
ollama serve

# Start the API server
python run_server.py
# OR: python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000
```

**Find the desktop's LAN IP:**
```powershell
ipconfig | findstr "IPv4"
```

Then tell your friend: `http://<that IP>:8000`

---

## Concurrency

- Default: **3 concurrent evaluations** (semaphore-capped)
- Each evaluation: ~15–30s on 8GB VRAM GPU (was 200s on CPU-only)
- If >3 jobs submitted: 4th waits in queue until one slot frees
- For 10 people at a forum: they submit → get job_id → poll → get result when ready
- No crash, no queue overflow — requests wait their turn

> [!TIP]
> Tell users "Analysis takes 20–30 seconds. We'll notify you when it's ready."
> On the frontend, show a progress spinner while polling `/status/{job_id}`.

---

## Error Handling

```json
// Job in error state:
{ "job_id": "...", "status": "error", "error": "LLM returned invalid JSON" }

// Auth failure:
{ "detail": "Invalid or missing API key — add header: X-API-Key: <key>" }

// File type error:
{ "detail": "Only PDF files accepted" }

// Job not found:
{ "detail": "Job 'xyz' not found" }
```
