"""
image_analyzer.py — Vision-based analysis of profile photo and cover banner screenshots.
Called by evaluator.py when image files are provided.
"""
import base64
from pathlib import Path
from typing import Optional


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def load_image_as_base64(image_path: str) -> tuple[str, str]:
    """
    Load an image file and return (base64_data, mime_type).
    Raises ValueError if unsupported format.
    """
    path = Path(image_path)
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported image format: {suffix}. Use {SUPPORTED_EXTENSIONS}")

    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    mime_type = mime_map[suffix]

    with open(image_path, "rb") as f:
        data = base64.b64encode(f.read()).decode("utf-8")

    return data, mime_type


def validate_image_file(image_path: str) -> dict:
    """
    Basic validation of an image file without calling any AI.
    Returns {valid: bool, reason: str, size_kb: float}
    """
    path = Path(image_path)
    if not path.exists():
        return {"valid": False, "reason": "File not found", "size_kb": 0}

    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        return {"valid": False, "reason": f"Unsupported format: {suffix}", "size_kb": 0}

    size_kb = path.stat().st_size / 1024
    if size_kb < 1:
        return {"valid": False, "reason": "File is too small (< 1KB) — may be corrupt", "size_kb": size_kb}
    if size_kb > 10 * 1024:  # 10MB
        return {"valid": False, "reason": "File is too large (> 10MB)", "size_kb": size_kb}

    return {"valid": True, "reason": "OK", "size_kb": round(size_kb, 1)}


def describe_image_evaluation_criteria(image_type: str) -> str:
    """
    Returns a description of what we're looking for in a given image type.
    Used to build prompts or display to user.
    """
    if image_type == "profile_photo":
        return (
            "Profile Photo Criteria:\n"
            "• Professional headshot (face clearly visible and centered)\n"
            "• Person alone (not a group photo)\n"
            "• Clean background (blurred or solid color — no busy scenes)\n"
            "• Professional attire (no casual clothes)\n"
            "• Good lighting (no harsh shadows or dark exposure)\n"
            "• No #OpenToWork green frame\n"
            "• High enough resolution to be clear at small sizes"
        )
    elif image_type == "cover_banner":
        return (
            "Cover Banner Criteria:\n"
            "• Not the default LinkedIn grey/blue banner\n"
            "• Communicates role/domain/skills within 3 seconds\n"
            "• Professional design quality\n"
            "• Optionally includes: name, role, top skills, email\n"
            "• Brand-consistent with the profile theme\n"
            "• No personal vacation/travel photos\n"
            "• Size: ideally 1584×396px or similar landscape ratio"
        )
    return "No specific criteria available."
