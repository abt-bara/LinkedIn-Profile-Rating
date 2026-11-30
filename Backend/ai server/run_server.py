#!/usr/bin/env python3
"""
run_server.py — Start the LinkedIn Evaluator FastAPI server.

Usage:
    python run_server.py              # uses port from ../shared/config/config.json (8000)
    python run_server.py --dev        # auto-reload for development
    python run_server.py --port 9000  # custom port
"""
import argparse
import json
import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))


def _default_port() -> int:
    """Read server_port.ai_server from Backend/shared/config/config.json, fallback 8000."""
    config_path = (BASE_DIR / ".." / "shared" / "config" / "config.json").resolve()
    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        port = data["server_port"]["ai_server"]
        if isinstance(port, int) and 1 <= port <= 65535:
            return port
    except Exception:
        pass
    return 8000


def main():
    # Ensure consistent working directory so uvicorn --reload finds src.api.server
    os.chdir(BASE_DIR)

    parser = argparse.ArgumentParser(description="LinkedIn Evaluator API Server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=_default_port())
    parser.add_argument("--dev", action="store_true", help="Enable auto-reload")
    args = parser.parse_args()

    from src.llm_client import (
        LLM_PROVIDER, OLLAMA_MODEL, OLLAMA_VISION_MODEL,
        OLLAMA_HOST, list_local_models, check_model_available, resolve_ollama_model,
    )

    print("=" * 60)
    print("LinkedIn Evaluator — AI Server")
    print("=" * 60)
    print(f"\nLLM Provider  : {LLM_PROVIDER.upper()}")
    print(f"Configured LLM: {OLLAMA_MODEL}")
    print(f"Vision model  : {OLLAMA_VISION_MODEL}")
    print(f"Ollama host   : {OLLAMA_HOST}")

    if LLM_PROVIDER == "ollama":
        print("\nChecking Ollama...")
        models = list_local_models()
        if any("ERROR" in m for m in models):
            print(f"[ERROR] Cannot reach Ollama at {OLLAMA_HOST}")
            print("        Start Ollama (`ollama serve`) then re-run.")
            sys.exit(1)

        print(f"[OK] Ollama running. Available models: {', '.join(models)}")
        active_model = resolve_ollama_model()
        if active_model != OLLAMA_MODEL:
            print(f"[WARN] '{OLLAMA_MODEL}' not found locally — falling back to '{active_model}'")
        else:
            print(f"[OK] Text model '{active_model}' ready")

        if not check_model_available(OLLAMA_VISION_MODEL.split(":")[0]):
            print(f"[INFO] Vision model '{OLLAMA_VISION_MODEL}' not found (only needed if evaluating screenshots)")
        else:
            print(f"[OK] Vision model '{OLLAMA_VISION_MODEL}' ready")

    # Auto-build KB if not built
    chroma_dir = BASE_DIR / "data" / "chroma_db"
    if not chroma_dir.exists() or not any(chroma_dir.iterdir()):
        print("\nKnowledge base not built yet — building now...")
        from src.rag.kb_builder import build_knowledge_base
        collection = build_knowledge_base()
        print(f"[OK] KB ready: {collection.count()} chunks")
    else:
        print(f"\n[OK] Knowledge base found at {chroma_dir}")

    import uvicorn
    print(f"\nStarting server at http://{args.host}:{args.port}")
    print(f"API docs : http://localhost:{args.port}/docs")
    print(f"Compat   : POST http://localhost:{args.port}/analyze")
    print(f"Reload   : {'ON (dev)' if args.dev else 'OFF'}")
    print(f"Concurrency limit: {os.getenv('MAX_CONCURRENT_EVALS', '3')}")
    print("\nPress Ctrl+C to stop.\n")

    uvicorn.run(
        "src.api.server:app",
        host=args.host,
        port=args.port,
        reload=args.dev,
        workers=1,
        log_level="info",
    )


if __name__ == "__main__":
    main()
