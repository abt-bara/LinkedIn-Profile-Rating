"""
llm_client.py — Unified LLM client
Supports:
  - Ollama (local, default) — llama3.1, llama3.2, llama3, qwen2.5vl, etc.
  - Gemini (cloud, fallback if Ollama is down)

Configure via .env:
  LLM_PROVIDER=ollama          # "ollama" or "gemini"
  OLLAMA_MODEL=llama3.1        # any model in `ollama list`
  OLLAMA_VISION_MODEL=qwen2.5vl:7b  # for image evaluation
  OLLAMA_HOST=http://localhost:11434  # Ollama server URL
  GEMINI_API_KEY=...           # only needed if LLM_PROVIDER=gemini
"""
import os
import base64
import json
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import ollama

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# ── Config ─────────────────────────────────────────────────────────────────────
LLM_PROVIDER        = os.getenv("LLM_PROVIDER", "ollama").lower()
OLLAMA_HOST         = os.getenv("OLLAMA_HOST", "http://localhost:11434")
OLLAMA_MODEL        = os.getenv("OLLAMA_MODEL", "llama3.1")
OLLAMA_VISION_MODEL = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:7b")
OLLAMA_NUM_CTX      = int(os.getenv("OLLAMA_NUM_CTX", "6144"))
OLLAMA_NUM_PREDICT  = int(os.getenv("OLLAMA_NUM_PREDICT", "2500"))
OLLAMA_KEEP_ALIVE   = os.getenv("OLLAMA_KEEP_ALIVE", "30m")


# ── Ollama client (lazy singleton) ─────────────────────────────────────────────
_ollama_client: Optional[ollama.Client] = None
_resolved_text_model: Optional[str] = None

def _get_ollama_client() -> ollama.Client:
    global _ollama_client
    if _ollama_client is None:
        _ollama_client = ollama.Client(host=OLLAMA_HOST)
    return _ollama_client


def resolve_ollama_model(preferred: Optional[str] = None) -> str:
    """Return configured Ollama text model if installed, otherwise pick an installed fallback."""
    global _resolved_text_model
    if preferred is None and _resolved_text_model is not None:
        return _resolved_text_model

    target = preferred or OLLAMA_MODEL
    models = list_local_models()
    if not models or any(m.startswith("ERROR:") for m in models):
        return target

    if any(m == target or m.split(":")[0] == target.split(":")[0] for m in models):
        chosen = target
    else:
        candidates = ["qwen2.5", "linkedin-evaluator", "llama3.1", "llama3.2", "llama3", "mistral"]
        chosen = next(
            (m for prefix in candidates for m in models if m.startswith(prefix) and "vl" not in m.lower()),
            target,
        )

    if preferred is None:
        _resolved_text_model = chosen
    return chosen


# ── Public API ─────────────────────────────────────────────────────────────────

def chat(prompt: str, model: Optional[str] = None, temperature: float = 0.3) -> str:
    """
    Send a text prompt and return the response string.
    Uses Ollama by default; falls back to Gemini if configured.
    """
    if LLM_PROVIDER == "gemini":
        return _gemini_chat(prompt, model=model, temperature=temperature)
    return _ollama_chat(prompt, model=resolve_ollama_model(model), temperature=temperature)


def chat_with_image(prompt: str, image_path: str, model: Optional[str] = None, temperature: float = 0.2) -> str:
    """
    Send a prompt + image and return the response string.
    Uses qwen2.5vl:7b (vision model) by default via Ollama.
    Falls back to Gemini vision if configured.
    """
    if LLM_PROVIDER == "gemini":
        return _gemini_vision(prompt, image_path, model=model, temperature=temperature)
    return _ollama_vision(prompt, image_path, model=model or OLLAMA_VISION_MODEL, temperature=temperature)


def list_local_models() -> list[str]:
    """List all models currently available in Ollama."""
    try:
        client = _get_ollama_client()
        models = client.list()
        return [m.model for m in models.models]
    except Exception as e:
        return [f"ERROR: {e}"]


def check_model_available(model_name: str) -> bool:
    """Check if a specific model is pulled in Ollama."""
    models = list_local_models()
    # Match by prefix (e.g. "llama3.1" matches "llama3.1:latest")
    return any(m.startswith(model_name.split(":")[0]) for m in models)


# ── Ollama backend ─────────────────────────────────────────────────────────────

def _ollama_chat(prompt: str, model: str, temperature: float) -> str:
    client = _get_ollama_client()
    response = client.chat(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        keep_alive=OLLAMA_KEEP_ALIVE,
        options={
            "temperature": temperature,
            "num_predict": OLLAMA_NUM_PREDICT,  # max tokens to generate
            "num_ctx": OLLAMA_NUM_CTX,          # tuned for GPU VRAM headroom
        },
    )
    return response.message.content


def _ollama_vision(prompt: str, image_path: str, model: str, temperature: float) -> str:
    """Send image + prompt to a vision-capable Ollama model."""
    client = _get_ollama_client()

    with open(image_path, "rb") as f:
        image_bytes = f.read()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    response = client.chat(
        model=model,
        messages=[{
            "role": "user",
            "content": prompt,
            "images": [image_b64],
        }],
        options={
            "temperature": temperature,
            "num_predict": 512,   # image eval is short JSON
            "num_ctx": 4096,
        },
    )
    return response.message.content


# ── Gemini backend (optional fallback) ────────────────────────────────────────

def _gemini_chat(prompt: str, model: Optional[str], temperature: float) -> str:
    try:
        import google.generativeai as genai
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY not set in .env")
        genai.configure(api_key=api_key)
        m = genai.GenerativeModel(model or "gemini-1.5-flash")
        resp = m.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                temperature=temperature, max_output_tokens=4096
            ),
        )
        return resp.text
    except ImportError:
        raise RuntimeError("google-generativeai not installed. Run: pip install google-generativeai")


def _gemini_vision(prompt: str, image_path: str, model: Optional[str], temperature: float) -> str:
    try:
        import google.generativeai as genai
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY not set in .env")
        genai.configure(api_key=api_key)

        suffix = Path(image_path).suffix.lower()
        mime_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        mime_type = mime_map.get(suffix, "image/jpeg")

        with open(image_path, "rb") as f:
            image_data = f.read()

        m = genai.GenerativeModel(model or "gemini-1.5-flash")
        resp = m.generate_content(
            [prompt, {"mime_type": mime_type, "data": image_data}],
            generation_config=genai.GenerationConfig(temperature=temperature, max_output_tokens=512),
        )
        return resp.text
    except ImportError:
        raise RuntimeError("google-generativeai not installed.")


# ── CLI test ──────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    print(f"Provider : {LLM_PROVIDER}")
    print(f"Text model: {OLLAMA_MODEL}")
    print(f"Vision model: {OLLAMA_VISION_MODEL}")
    print(f"\nAvailable Ollama models:")
    for m in list_local_models():
        print(f"  • {m}")

    print(f"\nTesting {OLLAMA_MODEL}...")
    resp = chat("Say hello in one sentence and tell me what you are.", temperature=0.1)
    print(f"Response: {resp}")
