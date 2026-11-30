"""
profile_structurer.py
Takes the raw parsed profile dict from pdf_parser and produces a clean,
LLM-ready summary with diagnostics (missing sections, language detection, etc.).
"""
import re
from typing import Optional


def structure_profile(raw: dict, objective: dict) -> dict:
    """
    Post-process the raw parsed profile:
    - Detect missing sections
    - Detect language inconsistencies
    - Flag obvious issues early (before LLM call, to give the LLM better context)
    - Compute a simple completeness score

    Returns an enriched profile dict with an added 'diagnostics' key.
    """
    diag = {
        "missing_sections": [],
        "language": _detect_language(raw),
        "has_open_to_work_indicator": _check_open_to_work(raw),
        "skills_count": len(raw.get("skills", [])),
        "experience_count": len(raw.get("experience", [])),
        "education_count": len(raw.get("education", [])),
        "certifications_count": len(raw.get("certifications", [])),
        "projects_count": len(raw.get("projects", [])),
        "recommendations_count": len(raw.get("recommendations", [])),
        "has_about": bool(raw.get("about", "").strip()),
        "has_featured": bool(raw.get("featured", "").strip()),
        "completeness_score": 0,
        "early_flags": [],
    }

    # Missing section detection
    if not raw.get("about", "").strip():
        diag["missing_sections"].append("About/Summary")
        diag["early_flags"].append("About section is empty — this is critical.")

    if not raw.get("experience"):
        diag["missing_sections"].append("Experience")
        diag["early_flags"].append("No experience entries found.")

    if not raw.get("skills"):
        diag["missing_sections"].append("Skills")
        diag["early_flags"].append("Skills section is empty.")

    if not raw.get("recommendations"):
        diag["early_flags"].append("No recommendations found.")

    if not raw.get("projects"):
        diag["early_flags"].append("No personal projects listed — critical for student profiles.")

    if not raw.get("certifications"):
        diag["early_flags"].append("No certifications listed.")

    # Headline issues
    headline = raw.get("headline", "")
    if headline:
        if len(headline) < 20:
            diag["early_flags"].append(f"Headline is very short ({len(headline)} chars): '{headline}'")
        generic_patterns = [
            r"^(computer science|engineering|student|étudiant|stagiaire)\s*$",
            r"looking for",
            r"open to work",
            r"disponible",
        ]
        for pat in generic_patterns:
            if re.search(pat, headline.lower()):
                diag["early_flags"].append(f"Headline appears generic: '{headline}'")
                break

    # Certifications quality check
    certs = raw.get("certifications", [])
    attendance_keywords = ["certificate of completion", "certificat de complétion", "attestation de suivi"]
    shady_certs = []
    for cert in certs:
        for kw in attendance_keywords:
            if kw in cert.lower():
                shady_certs.append(cert[:80])
                break
    if shady_certs:
        diag["early_flags"].append(
            f"Possible attendance-only certificates detected (no exam value): {shady_certs}"
        )

    # Coherence pre-check: does headline/about match objective domain?
    domain = objective.get("domain", "").lower()
    if domain and headline:
        domain_keywords = {
            "ai": ["ai", "machine learning", "deep learning", "ml", "nlp", "tensorflow"],
            "data": ["data", "sql", "analytics", "etl", "spark", "warehouse"],
            "web": ["web", "frontend", "backend", "react", "node", "fullstack"],
            "network": ["network", "cisco", "ccna", "routing", "switching"],
            "cybersecurity": ["security", "cyber", "pentest", "soc", "siem"],
            "devops": ["devops", "docker", "kubernetes", "ci/cd", "cloud"],
        }
        relevant_kws = domain_keywords.get(domain, [])
        combined_text = (headline + " " + raw.get("about", "")).lower()
        matches = [kw for kw in relevant_kws if kw in combined_text]
        if relevant_kws and not matches:
            diag["early_flags"].append(
                f"No '{domain}' keywords found in headline/about — may be incoherent with stated objective."
            )

    # Simple completeness score
    total_points = 0
    if raw.get("about", "").strip(): total_points += 15
    if raw.get("headline", "").strip(): total_points += 15
    if raw.get("experience"): total_points += 15
    if raw.get("education"): total_points += 10
    if raw.get("skills"): total_points += 15
    if raw.get("projects"): total_points += 15
    if raw.get("recommendations"): total_points += 10
    if raw.get("certifications"): total_points += 5
    diag["completeness_score"] = total_points  # out of 100

    result = dict(raw)
    result["diagnostics"] = diag
    return result


def _detect_language(raw: dict) -> str:
    """Simple heuristic language detection (English vs French)."""
    combined = " ".join([
        raw.get("about", ""),
        raw.get("headline", ""),
        " ".join(raw.get("experience", [])),
    ]).lower()

    fr_words = ["je", "mon", "ma", "mes", "les", "des", "une", "avec", "dans", "pour", "sur"]
    en_words = ["i", "my", "the", "and", "with", "for", "in", "on", "at", "as", "is"]

    fr_count = sum(1 for w in fr_words if f" {w} " in combined)
    en_count = sum(1 for w in en_words if f" {w} " in combined)

    if fr_count > en_count:
        return "french"
    elif en_count > fr_count:
        return "english"
    return "unknown"


def _check_open_to_work(raw: dict) -> bool:
    """Check if OpenToWork is mentioned (from PDF text — not photo frame)."""
    text = raw.get("raw_text", "").lower()
    return "open to work" in text or "#opentowork" in text


def format_profile_for_prompt(structured: dict) -> str:
    """
    Format a structured profile dict into a clean text block for the LLM prompt.
    """
    lines = []

    # Basics
    lines.append(f"NAME: {structured.get('name', 'Unknown')}")
    lines.append(f"HEADLINE: {structured.get('headline', '(empty)')}")
    lines.append(f"LOCATION: {structured.get('location', '(not provided)')}")
    lines.append("")

    # Diagnostics summary
    diag = structured.get("diagnostics", {})
    if diag.get("early_flags"):
        lines.append("PRE-SCREENING FLAGS:")
        for flag in diag["early_flags"]:
            lines.append(f"  ⚠ {flag}")
        lines.append("")

    if diag.get("missing_sections"):
        lines.append(f"MISSING SECTIONS: {', '.join(diag['missing_sections'])}")
        lines.append("")

    # Sections
    about = structured.get("about", "").strip()
    lines.append(f"ABOUT:\n{about if about else '(empty)'}")
    lines.append("")

    exp = structured.get("experience", [])
    lines.append("EXPERIENCE:")
    if exp:
        for e in exp:
            lines.append(f"  • {e.strip()}")
    else:
        lines.append("  (none)")
    lines.append("")

    edu = structured.get("education", [])
    lines.append("EDUCATION:")
    if edu:
        for e in edu:
            lines.append(f"  • {e.strip()}")
    else:
        lines.append("  (none)")
    lines.append("")

    certs = structured.get("certifications", [])
    lines.append("CERTIFICATIONS:")
    if certs:
        for c in certs:
            lines.append(f"  • {c.strip()}")
    else:
        lines.append("  (none)")
    lines.append("")

    skills = structured.get("skills", [])
    lines.append(f"SKILLS ({len(skills)} total):")
    if skills:
        lines.append("  " + ", ".join(skills[:20]))
        if len(skills) > 20:
            lines.append(f"  ... and {len(skills) - 20} more")
    else:
        lines.append("  (none)")
    lines.append("")

    projs = structured.get("projects", [])
    lines.append("PROJECTS:")
    if projs:
        for p in projs:
            lines.append(f"  • {p.strip()}")
    else:
        lines.append("  (none)")
    lines.append("")

    recs = structured.get("recommendations", [])
    lines.append(f"RECOMMENDATIONS: {len(recs)} found")
    lines.append("")

    langs = structured.get("languages", [])
    if langs:
        lines.append(f"LANGUAGES: {', '.join(langs)}")

    return "\n".join(lines)


def get_sparse_profile_note(structured: dict) -> str:
    """
    Returns a warning note to prepend to the LLM prompt when a profile
    is very sparse (completeness_score < 50), so the LLM doesn't hallucinate
    missing sections as present.
    """
    diag = structured.get("diagnostics", {})
    score = diag.get("completeness_score", 100)
    if score >= 50:
        return ""

    missing = diag.get("missing_sections", [])
    flags = diag.get("early_flags", [])
    note_lines = [
        "⚠️  EVALUATOR NOTE: This profile is VERY INCOMPLETE.",
        f"   Completeness score: {score}/100",
        f"   Missing sections detected: {', '.join(missing) if missing else 'unknown'}",
        f"   Pre-screening flags: {len(flags)} issue(s)",
        "",
        "   INSTRUCTIONS FOR THIS INCOMPLETE PROFILE:",
        "   - DO NOT assume any section is present if it shows '(none)' or '(empty)'.",
        "   - Score missing sections as 0.",
        "   - Each missing section is a CRITICAL issue — say so explicitly.",
        "   - Overall score must reflect how empty this profile is (likely 10-30/100).",
        "   - Do NOT invent or guess content that isn't in the profile data.",
        "   - Your job is to identify what IS missing and explain WHY it hurts.",
    ]
    return "\n".join(note_lines)
