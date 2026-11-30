#!/usr/bin/env python3
"""
test_evaluation.py — Test the full pipeline on a mock profile (no PDF needed)
or on a real LinkedIn PDF.

Usage:
    python test_evaluation.py                               # mock profile
    python test_evaluation.py path/to/profile.pdf          # real PDF, default AI/PFE/Master 2
    python test_evaluation.py path/to/profile.pdf Data PFE "Master 1"
    python test_evaluation.py path/to/profile.pdf AI PFE "Master 2" photo.png cover.png
"""
import sys
import json
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

# ── Mock profile (simulates a typical weak student profile) ───────────────────
MOCK_PROFILE = {
    "name": "Ahmed Ben Ali",
    "headline": "Computer Science Student",
    "location": "Tunis, Tunisia",
    "about": (
        "I am a passionate computer science student who loves technology. "
        "I am looking for an internship in artificial intelligence."
    ),
    "experience": [
        "Software Developer Intern | TechCorp Tunis | June 2024 – August 2024\n"
        "Worked on web development tasks using React and Node.js."
    ],
    "education": [
        "Master's in Computer Science | ESPRIT | 2023 – 2025\n"
        "Courses: Machine Learning, Data Structures, Algorithms, Databases, "
        "Civic Education, Physical Education, French Literature"
    ],
    "certifications": [
        "Introduction to Python — Coursera Certificate of Completion (2023)",
        "Machine Learning Specialization — Coursera Certificate of Completion (2024)",
    ],
    "skills": [
        "Python", "Machine Learning", "JavaScript", "React", "Node.js",
        "SQL", "Git", "Communication", "Teamwork", "Problem Solving",
        "Creativity", "Leadership", "Time Management", "Adaptability",
    ],
    "projects": [
        "Sentiment Analysis Web App — Analyzed Twitter data using NLTK and Scikit-learn."
    ],
    "recommendations": [],
    "languages": ["Arabic (Native)", "French (Professional)", "English (B2)"],
    "raw_text": "",
}

MOCK_OBJECTIVE = {
    "position_type": "PFE",
    "domain": "AI",
    "level": "Master 2",
    "timeline": "June 2025",
}


def run_mock():
    print("=" * 60)
    print("LinkedIn Evaluator — Mock Profile Test (Ollama)")
    print("=" * 60)

    # First check Ollama is reachable
    from src.llm_client import list_local_models, OLLAMA_MODEL, OLLAMA_VISION_MODEL, LLM_PROVIDER
    print(f"\n🔧 Provider   : {LLM_PROVIDER}")
    print(f"   Text model : {OLLAMA_MODEL}")
    print(f"   Vision     : {OLLAMA_VISION_MODEL}")

    if LLM_PROVIDER == "ollama":
        models = list_local_models()
        if any("ERROR" in m for m in models):
            print(f"\n❌ Cannot reach Ollama at localhost:11434")
            print("   Make sure Ollama is running: ollama serve")
            sys.exit(1)
        print(f"\n✅ Ollama running. Available models:")
        for m in models:
            print(f"   • {m}")

    print(f"\n👤 Profile : {MOCK_PROFILE['name']}")
    print(f"🎯 Goal    : {MOCK_OBJECTIVE['position_type']} in {MOCK_OBJECTIVE['domain']} ({MOCK_OBJECTIVE['level']})")
    print(f"📋 Headline: '{MOCK_PROFILE['headline']}'")

    from src.ingestion.profile_structurer import structure_profile
    from src.rag.retriever import build_context_for_evaluation
    from src.evaluation.evaluator import _run_text_evaluation
    from src.evaluation.report_schema import ProfileObjective

    print("\n⚙️  Pre-screening profile...")
    structured = structure_profile(MOCK_PROFILE, MOCK_OBJECTIVE)
    flags = structured.get("diagnostics", {}).get("early_flags", [])
    if flags:
        print(f"⚠️  {len(flags)} pre-screening flag(s):")
        for f in flags:
            print(f"   • {f}")

    print("\n📚 Building RAG context...")
    rag_ctx = build_context_for_evaluation(structured, MOCK_OBJECTIVE)
    print(f"   {len(rag_ctx):,} chars retrieved from knowledge base")

    print(f"\n🤖 Calling {OLLAMA_MODEL} (this takes 20-60s on first call)...")
    t0 = time.time()
    obj = ProfileObjective(**MOCK_OBJECTIVE)
    result = _run_text_evaluation(structured, obj, rag_ctx)
    elapsed = time.time() - t0

    _print_report(result, elapsed)

    out = Path("data/test_profiles/mock_evaluation_result.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n💾 Full report saved: {out}")
    return result


def run_pdf(pdf_path, domain, pos_type, level, photo=None, cover=None):
    print("=" * 60)
    print("LinkedIn Evaluator — Real Profile Test")
    print("=" * 60)
    print(f"\n📄 PDF     : {pdf_path}")
    print(f"🎯 Goal    : {pos_type} in {domain} ({level})")

    from src.evaluation.evaluator import evaluate_profile

    t0 = time.time()
    result = evaluate_profile(
        pdf_path=pdf_path,
        objective={"position_type": pos_type, "domain": domain, "level": level, "timeline": "2025"},
        photo_path=photo,
        cover_path=cover,
    )
    _print_report(result, time.time() - t0)

    out = Path(f"data/test_profiles/{Path(pdf_path).stem}_result.json")
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n💾 Full report: {out}")
    return result


def _print_report(r, elapsed):
    print(f"\n✅ Done in {elapsed:.1f}s\n")
    print("=" * 60)
    print("EVALUATION REPORT")
    print("=" * 60)
    print(f"\n🏆 Score : {r.get('overall_score', '?')}/100  [{r.get('score_band', '?')}]")
    print(f"\n📝 Summary:\n   {r.get('summary', 'N/A')}")

    sections = r.get("sections", {})
    if sections:
        print("\n📊 Section Scores:")
        for name, data in sections.items():
            if isinstance(data, dict):
                icon = {"good": "✅", "needs_work": "⚠️ ", "critical": "❌"}.get(data.get("verdict", ""), "• ")
                print(f"   {icon} {name.capitalize():20s} {data.get('score', '?')}/100")
                if name == "headline" and data.get("suggestion"):
                    print(f"      💡 Suggested: \"{data['suggestion']}\"")

    print("\n🚨 Top 3 Priorities:")
    for i, p in enumerate(r.get("top_3_priorities", []), 1):
        print(f"   {i}. {p}")

    if r.get("positive_highlights"):
        print("\n✨ Positives:")
        for h in r["positive_highlights"]:
            print(f"   + {h}")

    coh = r.get("coherence", {})
    if coh:
        print(f"\n🔗 Coherence: {coh.get('score', '?')}/100  [{coh.get('verdict', '?')}]")
        for issue in coh.get("issues", []):
            print(f"   ⚠ {issue}")

    if r.get("domain_specific_feedback"):
        print(f"\n🎯 Domain Advice:\n   {r['domain_specific_feedback']}")

    if r.get("raw_llm_output"):
        print(f"\n⚠️  [Parse error — raw LLM output snippet]:\n   {r['raw_llm_output'][:200]}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or not args[0].endswith(".pdf"):
        run_mock()
    else:
        pdf    = args[0]
        domain = args[1] if len(args) > 1 else "AI"
        ptype  = args[2] if len(args) > 2 else "PFE"
        level  = args[3] if len(args) > 3 else "Master 2"
        photo  = args[4] if len(args) > 4 else None
        cover  = args[5] if len(args) > 5 else None
        run_pdf(pdf, domain, ptype, level, photo, cover)
