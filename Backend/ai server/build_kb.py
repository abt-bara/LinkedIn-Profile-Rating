#!/usr/bin/env python3
"""
build_kb.py — Build the RAG knowledge base index.
Run this ONCE after setup, and again whenever you add new KB files.

Usage:
    python build_kb.py          # build if not already built
    python build_kb.py --force  # force rebuild from scratch
"""
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# Make src importable
sys.path.insert(0, str(BASE_DIR))

def main():
    force = "--force" in sys.argv or "-f" in sys.argv

    print("=" * 60)
    print("LinkedIn Evaluator — Knowledge Base Builder")
    print("=" * 60)

    kb_dir = BASE_DIR / "knowledge_base"
    md_files = list(kb_dir.glob("*.md"))
    if not md_files:
        print(f"❌ No markdown files found in {kb_dir}/")
        print("   Make sure knowledge_base/*.md files exist.")
        sys.exit(1)

    print(f"\n📚 Found {len(md_files)} knowledge base files:")
    for f in sorted(md_files):
        size = f.stat().st_size
        print(f"   • {f.name} ({size:,} bytes)")

    print(f"\n{'🔄 Rebuilding' if force else '🔨 Building'} vector index...")
    t0 = time.time()

    from src.rag.kb_builder import build_knowledge_base
    collection = build_knowledge_base(force_rebuild=force)

    elapsed = time.time() - t0
    count = collection.count()

    print(f"\n✅ Done! Indexed {count} chunks in {elapsed:.1f}s")
    print(f"   Vector DB saved to: data/chroma_db/")
    print(f"\nYou can now run:")
    print(f"   python test_evaluation.py              # test on a sample profile")
    print(f"   python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000")


if __name__ == "__main__":
    main()
