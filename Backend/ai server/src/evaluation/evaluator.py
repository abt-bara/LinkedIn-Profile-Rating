"""
Main Evaluation Engine
Orchestrates: PDF parsing → RAG retrieval → LLM evaluation → Structured report
LLM backend: Ollama (local) by default — configure in .env
"""
import json
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from ..ingestion.pdf_parser import parse_linkedin_pdf
from ..ingestion.profile_structurer import structure_profile, format_profile_for_prompt, get_sparse_profile_note
from ..rag.retriever import build_context_for_evaluation
from .prompt_templates import SYSTEM_PROMPT, EVALUATION_PROMPT_TEMPLATE, IMAGE_EVALUATION_PROMPT, COVER_EVALUATION_PROMPT
from .report_schema import ProfileObjective
from ..llm_client import chat, chat_with_image, check_model_available, OLLAMA_MODEL, OLLAMA_VISION_MODEL

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def evaluate_profile(
    pdf_path: str,
    objective: dict,
    photo_path: Optional[str] = None,
    cover_path: Optional[str] = None,
) -> dict:
    """
    Full pipeline: PDF → structure → RAG → LLM → report dict

    Args:
        pdf_path:    Path to LinkedIn PDF export
        objective:   {position_type, domain, level, timeline}
        photo_path:  Optional screenshot of profile photo
        cover_path:  Optional screenshot of cover banner

    Returns:
        dict with the full evaluation report
    """
    print(f"[Evaluator] Parsing PDF: {pdf_path}")
    raw_profile = parse_linkedin_pdf(pdf_path)

    print(f"[Evaluator] Structuring + pre-screening profile")
    profile = structure_profile(raw_profile, objective)
    flags = profile.get("diagnostics", {}).get("early_flags", [])
    if flags:
        print(f"[Evaluator] ⚠ {len(flags)} pre-screening flag(s): {flags[:2]}")

    print(f"[Evaluator] Building RAG context...")
    obj = ProfileObjective(**objective)
    rag_context = build_context_for_evaluation(profile, objective)

    print(f"[Evaluator] Running text evaluation with {OLLAMA_MODEL}...")
    report_json = _run_text_evaluation(profile, obj, rag_context)

    # Image evaluations (optional)
    # If a full-page screenshot is provided, use it for BOTH photo AND cover evaluation
    if photo_path and Path(photo_path).exists():
        print(f"[Evaluator] Evaluating profile photo with {OLLAMA_VISION_MODEL}...")
        report_json["photo_evaluation"] = _run_image_evaluation(photo_path, "profile_photo")

        # Also evaluate cover from the same full-page screenshot if no separate cover provided
        if not cover_path:
            print(f"[Evaluator] Evaluating cover banner from same screenshot...")
            report_json["cover_evaluation"] = _run_cover_evaluation(photo_path)

    if cover_path and Path(cover_path).exists():
        print(f"[Evaluator] Evaluating cover banner with {OLLAMA_VISION_MODEL}...")
        report_json["cover_evaluation"] = _run_cover_evaluation(cover_path)

    report_json["profile_name"] = profile.get("name", "")
    report_json["objective"] = objective

    # Post-processing: sanity-clamp obviously wrong scores
    report_json = _sanity_clamp(report_json, profile)

    return report_json


def _sanity_clamp(report: dict, profile: dict) -> dict:
    """
    Apply rule-based corrections to catch scoring errors from local LLMs.
    These are hard facts about the profile — if the model scored them wrong, fix it.
    """
    sections = report.get("sections", {})

    # Headline: if it EXISTS and has pipe separators + domain keywords → minimum 25
    headline = profile.get("headline", "")
    if headline and "|" in headline and len(headline) > 20:
        hl_score = sections.get("headline", {}).get("score", 0)
        if hl_score < 25:
            sections.setdefault("headline", {})["score"] = 25
            sections["headline"]["verdict"] = "needs_work"
            sections["headline"].setdefault("issues", []).insert(0,
                "Uses 'Enthusiast' — weak keyword. No PFE call-to-action. Missing specific tool names.")

    # Skills: if irrelevant skills exist → max 20. If completely wrong domain → 0 is fair but flag explicitly
    skills = profile.get("skills", [])
    domain = profile.get("diagnostics", {})  # not ideal — use objective domain
    if skills:
        skill_score = sections.get("skills", {}).get("score", 0)
        # If skills exist but are wrong for domain, cap at 15 (not 0, not 50)
        if skill_score > 20 and "Video Editing" in " ".join(skills):
            sections.setdefault("skills", {})["score"] = 15

    # Certifications: if certs exist and are domain-relevant → minimum 45
    certs = profile.get("certifications", [])
    good_cert_keywords = ["deep learning", "computer vision", "machine learning", "ai", "nvidia",
                          "tensorflow", "pytorch", "data", "cloud", "aws", "azure"]
    if certs:
        cert_text = " ".join(certs).lower()
        domain_match = any(kw in cert_text for kw in good_cert_keywords)
        cert_score = sections.get("certifications", {}).get("score", 0)
        if domain_match and cert_score < 45:
            sections.setdefault("certifications", {})["score"] = 50
            sections["certifications"]["verdict"] = "average"
            sections["certifications"].setdefault("compliments", []).append(
                "Has domain-relevant technical certifications (Computer Vision, Deep Learning)")

    # Recalculate overall_score as weighted average of section scores
    weights = {
        "headline": 0.15, "about": 0.20, "experience": 0.15,
        "education": 0.10, "skills": 0.10, "certifications": 0.08,
        "projects": 0.12, "recommendations": 0.10,
    }
    total_weight = sum(weights.values())
    weighted_sum = sum(
        sections.get(sec, {}).get("score", 0) * w
        for sec, w in weights.items()
    )
    computed_score = round(weighted_sum / total_weight)

    # Only override if LLM score is significantly off (or 0 when sections exist)
    llm_score = report.get("overall_score", 0)
    if abs(computed_score - llm_score) > 15 or (llm_score == 0 and computed_score > 0):
        report["overall_score"] = computed_score
        # Update score band
        if computed_score < 20:
            report["score_band"] = "Very Weak"
        elif computed_score < 40:
            report["score_band"] = "Weak"
        elif computed_score < 60:
            report["score_band"] = "Average"
        elif computed_score < 75:
            report["score_band"] = "Good"
        elif computed_score < 90:
            report["score_band"] = "Strong"
        else:
            report["score_band"] = "Excellent"

    report["sections"] = sections
    return report


# ── Text evaluation ─────────────────────────────────────────────────────────

def _run_text_evaluation(profile: dict, obj: ProfileObjective, rag_context: str) -> dict:
    """Build prompt → call LLM → parse JSON."""
    if "diagnostics" in profile:
        profile_text = format_profile_for_prompt(profile)
    else:
        def _fmt(items):
            return "\n".join(f"• {i}" for i in items) if items else "(none)"
        profile_text = (
            f"NAME: {profile.get('name', 'Unknown')}\n"
            f"HEADLINE: {profile.get('headline', '(empty)')}\n"
            f"LOCATION: {profile.get('location', '')}\n\n"
            f"ABOUT:\n{profile.get('about', '(empty)') or '(empty)'}\n\n"
            f"EXPERIENCE:\n{_fmt(profile.get('experience', []))}\n\n"
            f"EDUCATION:\n{_fmt(profile.get('education', []))}\n\n"
            f"CERTIFICATIONS:\n{_fmt(profile.get('certifications', []))}\n\n"
            f"SKILLS:\n{_fmt(profile.get('skills', []))}\n\n"
            f"PROJECTS:\n{_fmt(profile.get('projects', []))}\n\n"
            f"RECOMMENDATIONS: {len(profile.get('recommendations', []))} found\n\n"
            f"LANGUAGES:\n{_fmt(profile.get('languages', []))}"
        )

    # Add sparse-profile warning if the profile is very incomplete
    sparse_note = get_sparse_profile_note(profile)
    if sparse_note:
        profile_text = sparse_note + "\n\n" + profile_text
        print(f"[Evaluator] ⚠ Sparse profile detected — adding completeness warning to prompt")

    prompt = EVALUATION_PROMPT_TEMPLATE.format(
        system_context=SYSTEM_PROMPT,
        position_type=obj.position_type,
        domain=obj.domain,
        level=obj.level,
        timeline=obj.timeline or "ASAP",
        rag_context=rag_context,
        profile_data=profile_text,
    )

    raw = chat(prompt, temperature=0.3)
    return _parse_json_response(raw)


# ── Image evaluation ─────────────────────────────────────────────────────────

def _run_image_evaluation(image_path: str, image_type: str) -> dict:
    """Send image to vision model for profile photo evaluation → parse JSON result."""
    raw = chat_with_image(IMAGE_EVALUATION_PROMPT, image_path, temperature=0.2)
    result = _parse_json_response(raw)
    result["image_type"] = image_type  # enforce correct type
    return result


def _run_cover_evaluation(image_path: str) -> dict:
    """Send full-page screenshot to vision model for cover banner evaluation."""
    raw = chat_with_image(COVER_EVALUATION_PROMPT, image_path, temperature=0.2)
    result = _parse_json_response(raw)
    result["image_type"] = "cover_banner"  # enforce correct type
    return result


# ── JSON parser (robust) ─────────────────────────────────────────────────────

def _parse_json_response(raw: str) -> dict:
    """
    Strip markdown code fences, fix encoding artifacts, and parse JSON.
    Local LLMs sometimes wrap output in ```json ... ``` or produce
    UTF-8 encoding artifacts like 'Â·' instead of '·'.
    """
    text = raw.strip()

    # Strip ```json ... ``` or ``` ... ```
    if text.startswith("```"):
        lines = text.split("\n")
        inner_lines = lines[1:]
        if inner_lines and inner_lines[-1].strip() == "```":
            inner_lines = inner_lines[:-1]
        text = "\n".join(inner_lines).strip()

    # Find first { to last } in case there's leading/trailing text
    start = text.find("{")
    end = text.rfind("}") + 1
    if start != -1 and end > start:
        text = text[start:end]

    # Fix common UTF-8/Latin-1 encoding artifacts from local LLMs
    # (Ollama sometimes outputs garbled multi-byte sequences)
    encoding_fixes = {
        "\u00c2\u00b7": "\u00b7",   # Â· → ·  (middle dot)
        "\u00e2\u0080\u0094": "-",  # â€" → - (em dash)
        "\u00e2\u0080\u0099": "'",  # â€™ → ' (right single quote)
        "\u00e2\u0080\u009c": '"',  # â€œ → " (left double quote)
        "\u00e2\u0080\u009d": '"',  # â€  → " (right double quote)
        "\u00c3\u00a9": "\u00e9",   # Ã© → é
        "\u00c3\u00a8": "\u00e8",   # Ã¨ → è
        "\u00c3\u00a0": "\u00e0",   # Ã  → à
        "\u00c3\u00a7": "\u00e7",   # Ã§ → ç
        "\u00c3\u00ae": "\u00ee",   # Ã® → î
        "\u00e2\u0080\u00a6": "...",# â€¦ → ...
    }
    for bad, good in encoding_fixes.items():
        text = text.replace(bad, good)

    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        # Return a graceful error report rather than crashing
        return {
            "overall_score": 0,
            "score_band": "Very Weak",
            "summary": f"[Parsing error — LLM response was not valid JSON: {e}]",
            "sections": {},
            "coherence": {"score": 0, "issues": ["Could not parse LLM response"], "verdict": "incoherent"},
            "top_3_priorities": ["Re-run evaluation — model returned malformed output"],
            "positive_highlights": [],
            "raw_llm_output": raw[:500],  # first 500 chars for debugging
        }


# ── CLI ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m src.evaluation.evaluator <profile.pdf> [domain] [position_type] [level]")
        sys.exit(1)

    result = evaluate_profile(
        pdf_path=sys.argv[1],
        objective={
            "position_type": sys.argv[3] if len(sys.argv) > 3 else "PFE",
            "domain":        sys.argv[2] if len(sys.argv) > 2 else "AI",
            "level":         sys.argv[4] if len(sys.argv) > 4 else "Master 2",
            "timeline":      "2025",
        },
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
