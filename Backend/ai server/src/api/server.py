"""
FastAPI Server — LinkedIn Profile Evaluator AI Core
Handles 3-10 concurrent users with async semaphore queuing.
LLM: Ollama (local) by default
"""
import asyncio
import uuid
import os
from pathlib import Path
from typing import Optional, Literal

from fastapi import FastAPI, File, Form, UploadFile, HTTPException, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security.api_key import APIKeyHeader
import aiofiles
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")

from src.api.concurrency import MAX_CONCURRENT, semaphore

UPLOAD_DIR = BASE_DIR / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

API_KEY = os.getenv("API_KEY", "").strip()  # empty = no auth required

app = FastAPI(
    title="LinkedIn Profile Evaluator API",
    description="AI-powered LinkedIn profile evaluation — running on local Ollama LLM",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory job store (swap for Redis in production)
jobs: dict[str, dict] = {}

# Optional API key auth
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

async def _verify_key(key: Optional[str] = Depends(_api_key_header)):
    if API_KEY and key != API_KEY:
        raise HTTPException(401, "Invalid or missing API key — add header: X-API-Key: <key>")
    return key


# ── Welcome ───────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return {
        "service": "LinkedIn Profile Evaluator AI",
        "version": "1.1.0",
        "status": "running",
        "endpoints": {
            "POST /analyze": "Gateway-compatible endpoint (friend's backend format)",
            "POST /evaluate": "Submit PDF for async evaluation (returns job_id)",
            "GET  /status/{job_id}": "Poll for result",
            "POST /evaluate/sync": "Synchronous evaluation (waits for result)",
            "GET  /health": "Health check + LLM info",
            "GET  /models": "List available Ollama models",
            "GET  /jobs": "List active jobs",
        },
        "auth": "Required (X-API-Key header)" if API_KEY else "Disabled",
    }

# Mount gateway-compatible /analyze endpoint
from src.api.analyze_compat import router as compat_router  # noqa: E402
app.include_router(compat_router)


# ── Health ─────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    """Health check — also reports which LLM is configured."""
    from src.llm_client import LLM_PROVIDER, OLLAMA_MODEL, OLLAMA_VISION_MODEL, OLLAMA_HOST, list_local_models
    provider_info = {
        "provider": LLM_PROVIDER,
        "text_model": OLLAMA_MODEL,
        "vision_model": OLLAMA_VISION_MODEL,
        "ollama_host": OLLAMA_HOST,
    }
    if LLM_PROVIDER == "ollama":
        try:
            provider_info["available_models"] = list_local_models()
        except Exception as e:
            provider_info["ollama_error"] = str(e)
    return {"status": "ok", "version": "1.0.0", "llm": provider_info}


@app.get("/models")
async def list_models():
    """List all locally available Ollama models."""
    from src.llm_client import list_local_models
    return {"models": list_local_models()}


# ── Async evaluation (submit + poll) ──────────────────────────────────────────

@app.post("/evaluate")
async def evaluate_linkedin_profile(
    background_tasks: BackgroundTasks,
    pdf: UploadFile = File(..., description="LinkedIn PDF export"),
    position_type: Literal["PFE", "Internship", "Part-time", "Summer", "Full-time"] = Form(...),
    domain: str = Form(..., description="AI | Data | Web | Network | Cybersecurity | DevOps"),
    level: str = Form(..., description="Licence 1-3 | Master 1-2 | Doctorat | Graduate"),
    timeline: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None, description="Profile photo screenshot (optional)"),
    cover: Optional[UploadFile] = File(None, description="Cover banner screenshot (optional)"),
    _key: str = Depends(_verify_key),
):
    """
    Submit a LinkedIn profile for evaluation.
    Returns job_id immediately — poll /status/{job_id} for the result.
    """
    if not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")

    job_id = str(uuid.uuid4())

    pdf_path = UPLOAD_DIR / f"{job_id}_profile.pdf"
    async with aiofiles.open(pdf_path, "wb") as f:
        await f.write(await pdf.read())

    photo_path, cover_path = None, None
    if photo:
        photo_path = UPLOAD_DIR / f"{job_id}_photo{Path(photo.filename).suffix or '.png'}"
        async with aiofiles.open(photo_path, "wb") as f:
            await f.write(await photo.read())
    if cover:
        cover_path = UPLOAD_DIR / f"{job_id}_cover{Path(cover.filename).suffix or '.png'}"
        async with aiofiles.open(cover_path, "wb") as f:
            await f.write(await cover.read())

    jobs[job_id] = {"status": "queued", "result": None, "error": None}

    background_tasks.add_task(
        _run_job,
        job_id=job_id,
        pdf_path=str(pdf_path),
        objective={"position_type": position_type, "domain": domain, "level": level, "timeline": timeline},
        photo_path=str(photo_path) if photo_path else None,
        cover_path=str(cover_path) if cover_path else None,
    )

    return {
        "job_id": job_id,
        "status": "queued",
        "poll_url": f"/status/{job_id}",
        "message": f"Queued. Max concurrent: {MAX_CONCURRENT}. Poll /status/{job_id} every 3-5s.",
    }


@app.get("/status/{job_id}")
async def get_status(job_id: str):
    """Poll for evaluation result. Status: queued → processing → done | error"""
    if job_id not in jobs:
        raise HTTPException(404, f"Job '{job_id}' not found")
    job = jobs[job_id]
    resp = {"job_id": job_id, "status": job["status"]}
    if job["status"] == "done":
        resp["result"] = job["result"]
    elif job["status"] == "error":
        resp["error"] = job["error"]
    return resp


@app.get("/jobs")
async def list_jobs():
    """List all jobs and their statuses (useful for debugging)."""
    return {
        jid: {"status": j["status"]}
        for jid, j in jobs.items()
    }


# ── Sync evaluation (for testing) ─────────────────────────────────────────────

@app.post("/evaluate/sync")
async def evaluate_sync(
    pdf: UploadFile = File(...),
    position_type: Literal["PFE", "Internship", "Part-time", "Summer", "Full-time"] = Form(...),
    domain: str = Form(...),
    level: str = Form(...),
    timeline: Optional[str] = Form(None),
    photo: Optional[UploadFile] = File(None),
    cover: Optional[UploadFile] = File(None),
):
    """Synchronous endpoint — waits and returns result directly. For testing only."""
    if not pdf.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")

    job_id = str(uuid.uuid4())
    pdf_path = UPLOAD_DIR / f"{job_id}_profile.pdf"
    async with aiofiles.open(pdf_path, "wb") as f:
        await f.write(await pdf.read())

    photo_path, cover_path = None, None
    if photo:
        photo_path = UPLOAD_DIR / f"{job_id}_photo{Path(photo.filename).suffix or '.png'}"
        async with aiofiles.open(photo_path, "wb") as f:
            await f.write(await photo.read())
    if cover:
        cover_path = UPLOAD_DIR / f"{job_id}_cover{Path(cover.filename).suffix or '.png'}"
        async with aiofiles.open(cover_path, "wb") as f:
            await f.write(await cover.read())

    async with semaphore:
        result = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: _call_evaluator(
                str(pdf_path),
                {"position_type": position_type, "domain": domain, "level": level, "timeline": timeline},
                str(photo_path) if photo_path else None,
                str(cover_path) if cover_path else None,
            )
        )
    return result


# ── Background runner ──────────────────────────────────────────────────────────

async def _run_job(job_id, pdf_path, objective, photo_path, cover_path):
    async with semaphore:
        jobs[job_id]["status"] = "processing"
        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: _call_evaluator(pdf_path, objective, photo_path, cover_path),
            )
            jobs[job_id]["status"] = "done"
            jobs[job_id]["result"] = result
        except Exception as e:
            jobs[job_id]["status"] = "error"
            jobs[job_id]["error"] = str(e)


def _call_evaluator(pdf_path, objective, photo_path, cover_path):
    from src.evaluation.evaluator import evaluate_profile
    return evaluate_profile(
        pdf_path=pdf_path,
        objective=objective,
        photo_path=photo_path,
        cover_path=cover_path,
    )


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.server:app", host="0.0.0.0", port=8000, reload=False, workers=1)
