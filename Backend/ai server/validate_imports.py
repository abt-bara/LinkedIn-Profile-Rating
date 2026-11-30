#!/usr/bin/env python3
"""
validate_imports.py — Quick sanity check. No API calls, no PDF needed.
Run this after setup to confirm all packages are installed.

Usage: python validate_imports.py
"""
import sys

checks = [
    ("pdfplumber",          "pdfplumber"),
    ("chromadb",            "chromadb"),
    ("fastapi",             "fastapi"),
    ("uvicorn",             "uvicorn"),
    ("pydantic",            "pydantic"),
    ("aiofiles",            "aiofiles"),
    ("dotenv",              "python-dotenv"),
    ("PIL",                 "Pillow"),
    ("httpx",               "httpx"),
    ("ollama",              "ollama"),
]

# Optional packages (not required by default config)
optional_checks = [
    ("sentence_transformers", "sentence-transformers (optional)"),
]

print("Checking required packages...\n")
errors = []
for module, package in checks:
    try:
        __import__(module)
        print(f"  ✅ {package}")
    except ImportError as e:
        print(f"  ❌ {package}  → {e}")
        errors.append(package)

# Check Ollama connectivity
print("\nChecking Ollama...")
try:
    import ollama
    from dotenv import load_dotenv
    import os
    load_dotenv()
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    c = ollama.Client(host=host)
    models = [m.model for m in c.list().models]
    print(f"  ✅ Ollama running at {host}")
    print(f"     Models: {', '.join(models)}")
except Exception as e:
    print(f"  ⚠️  Ollama not reachable: {e}")
    print(f"     Start it with: ollama serve")

print()
if errors:
    print(f"❌ {len(errors)} package(s) missing: {', '.join(errors)}")
    print("   Run: python -m pip install -r requirements.txt")
    sys.exit(1)
else:
    print("✅ All packages installed!\n")
    print("Next steps:")
    print("  python build_kb.py          # build RAG vector index (run once)")
    print("  python test_evaluation.py   # test with mock profile")
    print("  python run_server.py        # start the API server")
