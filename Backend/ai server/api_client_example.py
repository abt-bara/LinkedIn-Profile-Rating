#!/usr/bin/env python3
"""
api_client_example.py — Example for your friend showing how to call the API.
This is what your friend's backend should do to call your AI service.

Usage:
    python api_client_example.py path/to/profile.pdf
"""
import sys
import json
import time
import httpx

API_BASE = "http://localhost:8000"  # Change to your server IP for production


def evaluate_profile_async(pdf_path: str, photo_path: str = None, cover_path: str = None):
    """
    Full async flow:
    1. Submit → get job_id
    2. Poll until done
    3. Return result
    """
    # ── Step 1: Submit ───────────────────────────────────────────────────────
    print(f"📤 Submitting profile: {pdf_path}")

    files = {"pdf": ("profile.pdf", open(pdf_path, "rb"), "application/pdf")}
    if photo_path:
        files["photo"] = ("photo.png", open(photo_path, "rb"), "image/png")
    if cover_path:
        files["cover"] = ("cover.png", open(cover_path, "rb"), "image/png")

    data = {
        "position_type": "PFE",    # PFE | Internship | Part-time | Summer | Full-time
        "domain": "AI",             # AI | Data | Web | Network | Cybersecurity | DevOps
        "level": "Master 2",        # Licence 1-3 | Master 1-2 | Doctorat | Graduate
        "timeline": "June 2025",    # optional
    }

    with httpx.Client(timeout=30) as client:
        resp = client.post(f"{API_BASE}/evaluate", files=files, data=data)
        resp.raise_for_status()
        job = resp.json()

    job_id = job["job_id"]
    print(f"✅ Job submitted: {job_id}")
    print(f"   Status: {job['status']}")

    # ── Step 2: Poll until done ──────────────────────────────────────────────
    print("⏳ Waiting for evaluation...")

    with httpx.Client(timeout=10) as client:
        while True:
            time.sleep(3)
            resp = client.get(f"{API_BASE}/status/{job_id}")
            resp.raise_for_status()
            status_data = resp.json()

            status = status_data["status"]
            print(f"   Status: {status}")

            if status == "done":
                return status_data["result"]
            elif status == "error":
                raise RuntimeError(f"Evaluation failed: {status_data.get('error')}")


def evaluate_profile_sync(pdf_path: str, photo_path: str = None, cover_path: str = None):
    """
    Synchronous call — waits for result directly.
    Use for testing only. For production use evaluate_profile_async().
    """
    files = {"pdf": ("profile.pdf", open(pdf_path, "rb"), "application/pdf")}
    if photo_path:
        files["photo"] = ("photo.png", open(photo_path, "rb"), "image/png")
    if cover_path:
        files["cover"] = ("cover.png", open(cover_path, "rb"), "image/png")

    data = {
        "position_type": "PFE",
        "domain": "AI",
        "level": "Master 2",
        "timeline": "June 2025",
    }

    print(f"📤 Submitting for sync evaluation (may take 20-40s)...")
    t0 = time.time()
    with httpx.Client(timeout=120) as client:
        resp = client.post(f"{API_BASE}/evaluate/sync", files=files, data=data)
        resp.raise_for_status()
        result = resp.json()

    print(f"✅ Done in {time.time() - t0:.1f}s")
    return result


def print_summary(result: dict):
    """Print a human-readable summary of the evaluation."""
    print("\n" + "=" * 60)
    print("EVALUATION RESULT")
    print("=" * 60)
    print(f"👤 Profile:  {result.get('profile_name', 'Unknown')}")
    print(f"🏆 Score:    {result.get('overall_score', '?')}/100  [{result.get('score_band', '?')}]")
    print(f"\n📝 Summary:\n   {result.get('summary', 'N/A')}")

    sections = result.get("sections", {})
    if sections:
        print("\n📊 Section Scores:")
        for section, data in sections.items():
            if isinstance(data, dict):
                score = data.get("score", "?")
                verdict = data.get("verdict", "")
                icon = {"good": "✅", "needs_work": "⚠️ ", "critical": "❌"}.get(verdict, "• ")
                print(f"   {icon} {section.capitalize():20s} {score}/100")

    print("\n🚨 Top 3 Priorities:")
    for i, p in enumerate(result.get("top_3_priorities", []), 1):
        print(f"   {i}. {p}")

    if result.get("positive_highlights"):
        print("\n✨ Positives:")
        for h in result["positive_highlights"]:
            print(f"   + {h}")

    coh = result.get("coherence", {})
    if coh:
        print(f"\n🔗 Coherence: {coh.get('score', '?')}/100  [{coh.get('verdict', '?')}]")
        for issue in coh.get("issues", []):
            print(f"   ⚠ {issue}")

    if result.get("photo_evaluation"):
        p = result["photo_evaluation"]
        print(f"\n📸 Photo: {p.get('score', '?')}/100  [{p.get('verdict', '?')}]")
        for issue in p.get("issues", []):
            print(f"   ⚠ {issue}")

    if result.get("cover_evaluation"):
        c = result["cover_evaluation"]
        print(f"\n🖼️  Cover: {c.get('score', '?')}/100  [{c.get('verdict', '?')}]")
        for issue in c.get("issues", []):
            print(f"   ⚠ {issue}")


if __name__ == "__main__":
    # Check health first
    try:
        resp = httpx.get(f"{API_BASE}/health", timeout=5)
        print(f"✅ Server is up: {resp.json()}")
    except Exception:
        print(f"❌ Server not reachable at {API_BASE}")
        print("   Start it with: python run_server.py")
        sys.exit(1)

    if len(sys.argv) < 2:
        print("Usage: python api_client_example.py path/to/profile.pdf [photo.png] [cover.png]")
        sys.exit(1)

    pdf = sys.argv[1]
    photo = sys.argv[2] if len(sys.argv) > 2 else None
    cover = sys.argv[3] if len(sys.argv) > 3 else None

    # Use sync for simplicity in the example
    result = evaluate_profile_sync(pdf, photo, cover)
    print_summary(result)

    # Save to JSON
    out = f"{pdf.replace('.pdf', '')}_evaluation.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"\n💾 Full report saved: {out}")
