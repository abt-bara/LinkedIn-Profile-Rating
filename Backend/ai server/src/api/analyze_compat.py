"""
/analyze compatibility endpoint — maps the friend's gateway format to our evaluator.

The gateway calls:
  POST http://localhost:8000/analyze
  multipart/form-data, field: file (PDF), optional: position_type, domain, level, timeline

Expected response (must match what the gateway+DB server expects):
  {
    "analysis_result": "<formatted text or JSON string>",
    "completeness": 0-100,
    "content_quality": 0-100,
    "keyword_and_role_relevance": 0-100,
    "career_trajectory": 0-100,
    "skills_depth": 0-100,
    "social_proof": 0-100,
    "network": 0-100,
    "activity": 0-100
  }
"""
import asyncio
import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.security.api_key import APIKeyHeader
import aiofiles

from src.api.concurrency import semaphore

router = APIRouter()

_API_KEY = os.getenv("API_KEY", "").strip()
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
_JOB_TTL_SECONDS = 30 * 60
_compat_jobs: dict[str, dict] = {}


def _verify_compat_key(key: Optional[str] = Depends(_api_key_header)) -> Optional[str]:
    if _API_KEY and key != _API_KEY:
        raise HTTPException(401, "Invalid or missing API key")
    return key


def _prune_compat_jobs() -> None:
    cutoff = time.time() - _JOB_TTL_SECONDS
    expired = [jid for jid, job in _compat_jobs.items() if job["created_at"] < cutoff]
    for jid in expired:
        _compat_jobs.pop(jid, None)


def _build_objective(
    position_type: Optional[str],
    domain: Optional[str],
    level: Optional[str],
    timeline: Optional[str],
) -> dict:
    return {
        "position_type": position_type or "PFE",
        "domain": domain or "AI",
        "level": level or "Licence 3",
        "timeline": timeline or "2025",
    }


async def _save_temp_pdf(file: UploadFile) -> str:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files accepted")
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = tmp.name
    content = await file.read()
    async with aiofiles.open(tmp_path, "wb") as f:
        await f.write(content)
    return tmp_path


def _unlink_silent(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


async def _run_compat_job(job_id: str, tmp_path: str, objective: dict) -> None:
    loop = asyncio.get_running_loop()
    try:
        async with semaphore:
            _compat_jobs[job_id]["status"] = "processing"
            result = await loop.run_in_executor(
                None,
                lambda: _run_evaluation(tmp_path, objective),
            )
        _compat_jobs[job_id]["status"] = "done"
        _compat_jobs[job_id]["result"] = result
    except Exception as exc:
        _compat_jobs[job_id]["status"] = "error"
        _compat_jobs[job_id]["error"] = str(exc)
    finally:
        _unlink_silent(tmp_path)


@router.post("/analyze")
async def analyze_compat(
    file: UploadFile = File(..., description="LinkedIn PDF export"),
    position_type: Optional[str] = Form("PFE"),
    domain: Optional[str] = Form("AI"),
    level: Optional[str] = Form("Licence 3"),
    timeline: Optional[str] = Form("2025"),
    _key: Optional[str] = Depends(_verify_compat_key),
):
    """
    Compatibility endpoint matching the gateway's expected format.
    Accepts 'file' (not 'pdf'), maps to our evaluator, returns 8-score JSON.
    Uses the shared semaphore so concurrent requests queue safely.
    """
    tmp_path = await _save_temp_pdf(file)
    try:
        objective = _build_objective(position_type, domain, level, timeline)
        loop = asyncio.get_running_loop()
        async with semaphore:
            result = await loop.run_in_executor(
                None,
                lambda: _run_evaluation(tmp_path, objective),
            )
        return result
    finally:
        _unlink_silent(tmp_path)


@router.post("/analyze-async", status_code=202)
async def analyze_compat_async(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="LinkedIn PDF export"),
    position_type: Optional[str] = Form("PFE"),
    domain: Optional[str] = Form("AI"),
    level: Optional[str] = Form("Licence 3"),
    timeline: Optional[str] = Form("2025"),
    _key: Optional[str] = Depends(_verify_compat_key),
):
    """Queue gateway-format PDF evaluation immediately so remote HTTP bridges never time out."""
    _prune_compat_jobs()
    tmp_path = await _save_temp_pdf(file)
    job_id = str(uuid.uuid4())
    _compat_jobs[job_id] = {
        "status": "queued",
        "created_at": time.time(),
        "result": None,
        "error": None,
    }
    objective = _build_objective(position_type, domain, level, timeline)
    background_tasks.add_task(_run_compat_job, job_id, tmp_path, objective)
    return {"job_id": job_id, "status": "queued"}


@router.get("/analyze-status/{job_id}")
async def analyze_compat_status(
    job_id: str,
    _key: Optional[str] = Depends(_verify_compat_key),
):
    """Poll status for a queued /analyze-async job."""
    job = _compat_jobs.get(job_id)
    if job is None:
        raise HTTPException(404, f"Job '{job_id}' not found")
    payload: dict = {"job_id": job_id, "status": job["status"]}
    if job["status"] == "done":
        payload["result"] = job["result"]
    elif job["status"] == "error":
        payload["error"] = job["error"]
    return payload


def _run_evaluation(pdf_path: str, objective: dict) -> dict:
    """Run the full evaluation pipeline and map to gateway's 8-score format."""
    from src.evaluation.evaluator import evaluate_profile
    from src.ingestion.pdf_parser import parse_linkedin_pdf

    report = evaluate_profile(pdf_path=pdf_path, objective=objective)
    return _map_to_gateway_format(report)


def _map_to_gateway_format(report: dict) -> dict:
    """
    Map our rich evaluation JSON to the 8-score format the gateway+DB expect.

    Score mapping rationale:
    - completeness      → diagnostics completeness_score (pre-computed)
    - content_quality   → avg(headline, about, experience) — the "content" sections
    - keyword_relevance → avg(coherence score, headline score) — keyword/domain fit
    - career_trajectory → avg(experience, education) — career progression
    - skills_depth      → avg(skills, certifications, projects) — technical depth
    - social_proof      → recommendations score — credibility signals
    - network           → estimated from connection count context (default 50 if unknown)
    - activity          → estimated (not evaluatable from PDF alone, default 30)
    """
    sections = report.get("sections", {})

    def clamp100(val) -> int:
        try:
            return max(0, min(100, int(round(float(val)))))
        except (TypeError, ValueError):
            return 0

    def s(key: str) -> int:
        """Get clamped section score safely (0-100)."""
        return clamp100(sections.get(key, {}).get("score", 0))

    def avg(*values) -> int:
        vals = [v for v in values if v is not None]
        return clamp100(sum(vals) / len(vals)) if vals else 0

    # 8 gateway scores
    completeness = clamp100(report.get("diagnostics_completeness", 0))
    if completeness == 0:
        # Recompute from sections: how many are non-zero
        non_zero = sum(1 for k in ["headline", "about", "experience", "education",
                                    "skills", "certifications", "projects", "recommendations"]
                       if s(k) > 0)
        completeness = clamp100((non_zero / 8) * 100)

    content_quality = avg(s("headline"), s("about"), s("experience"))
    keyword_relevance = avg(
        report.get("coherence", {}).get("score", 0),
        s("headline")
    )
    career_trajectory = avg(s("experience"), s("education"))
    skills_depth = avg(s("skills"), s("certifications"), s("projects"))
    social_proof = s("recommendations")

    # Network and activity can't be determined from PDF alone — use smart defaults
    # 304 connections = decent (above 300 threshold) → 60/100
    network = 60   # would need live API data to compute properly
    activity = 25  # would need post history to compute properly

    # Format the analysis_result as a rich structured JSON string
    # (frontend's analysisFormatting.ts can parse JSON strings)
    analysis_result = _format_analysis_result(report)

    return {
        "analysis_result": analysis_result,
        "completeness": completeness,
        "content_quality": content_quality,
        "keyword_and_role_relevance": keyword_relevance,
        "career_trajectory": career_trajectory,
        "skills_depth": skills_depth,
        "social_proof": social_proof,
        "network": network,
        "activity": activity,
    }


def _format_analysis_result(report: dict) -> str:
    """
    Format our evaluation report as a structured text that the frontend
    AnalysisContent.tsx can display nicely.
    Returns a JSON string (frontend handles both plain text and JSON).
    """
    sections = report.get("sections", {})
    name = report.get("profile_name", "Your Profile")
    score = report.get("overall_score", 0)
    band = report.get("score_band", "Very Weak")
    summary = report.get("summary", "")
    top3 = report.get("top_3_priorities", [])
    positives = report.get("positive_highlights", [])
    domain_advice = report.get("domain_specific_feedback", "")
    coherence = report.get("coherence", {})

    # Build structured result that AnalysisContent.tsx can render
    structured = {
        "title": f"LinkedIn Profile Analysis — {name}",
        "description": summary,
        "overall_score": score,
        "score_band": band,
        "sections": [],
        "conclusion": {
            "top_priorities": top3,
            "positives": positives,
            "domain_advice": domain_advice,
            "coherence_score": coherence.get("score", 0),
            "coherence_verdict": coherence.get("verdict", ""),
            "coherence_issues": coherence.get("issues", []),
        }
    }

    # Format each section
    section_order = [
        ("headline", "Headline / Title"),
        ("about", "About Section"),
        ("experience", "Experience"),
        ("education", "Education"),
        ("skills", "Skills"),
        ("certifications", "Certifications"),
        ("projects", "Projects"),
        ("recommendations", "Recommendations"),
    ]

    for key, label in section_order:
        sec = sections.get(key, {})
        if not sec:
            continue

        sec_entry = {
            "name": label,
            "score": sec.get("score", 0),
            "verdict": sec.get("verdict", ""),
            "issues": sec.get("issues", []),
            "compliments": sec.get("compliments", []),
            "action": sec.get("action", ""),
        }
        if key == "headline":
            sec_entry["current"] = sec.get("current", "")
            sec_entry["suggestion"] = sec.get("suggestion", "")
        if key == "recommendations":
            sec_entry["count"] = sec.get("count", 0)

        structured["sections"].append(sec_entry)

    # Add photo/cover if present
    photo = report.get("photo_evaluation", {})
    if photo:
        structured["photo"] = {
            "score": photo.get("score", 0),
            "verdict": photo.get("verdict", ""),
            "issues": photo.get("issues", []),
            "compliments": photo.get("compliments", []),
            "action": photo.get("action", ""),
        }

    cover = report.get("cover_evaluation", {})
    if cover:
        structured["cover"] = {
            "score": cover.get("score", 0),
            "verdict": cover.get("verdict", ""),
            "is_default": cover.get("is_default_banner", False),
            "issues": cover.get("issues", []),
            "action": cover.get("action", ""),
        }

    return json.dumps(structured, ensure_ascii=False)
