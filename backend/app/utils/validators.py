"""
Input validation, safe media filename sanitization, and Strands JSON recipe validation.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

from fastapi import HTTPException, status

from app.models.recipe import RecipeDocument


ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}
ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac", ".webm"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

ALLOWED_VIDEO_MIME_PREFIXES = ("video/", "application/octet-stream")
ALLOWED_AUDIO_MIME_PREFIXES = ("audio/", "video/webm", "application/octet-stream")
ALLOWED_IMAGE_MIME_PREFIXES = ("image/",)

VAGUE_EXPRESSIONS = (
    "thoda",
    "thoda sa",
    "thoda jeha",
    "andaze",
    "andaaz",
    "zarurat",
    "mutthi",
    "hisaab",
    "chutki",
    "as required",
    "a little",
    "handful",
    "pinch",
)


def sanitize_filename(filename: str, fallback_ext: str = ".bin") -> Tuple[str, str]:
    """
    Strip directory traversal components and unsafe characters from an uploaded filename.
    Returns (safe_filename, lower_extension).
    """
    raw_name = Path(filename or f"upload{fallback_ext}").name
    ext = Path(raw_name).suffix.lower() or fallback_ext
    stem = Path(raw_name).stem
    safe_stem = re.sub(r"[^a-zA-Z0-9._-]+", "_", stem).strip("._-") or "media"
    safe_stem = safe_stem[:60]
    unique_prefix = uuid.uuid4().hex[:8]
    return f"{unique_prefix}_{safe_stem}{ext}", ext


def validate_media_upload(
    filename: str,
    content_type: str | None,
    size_bytes: int,
    media_type: str,
    max_bytes: int,
) -> Tuple[str, str]:
    """Validate uploaded video/image type, extension, and size."""
    if size_bytes <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    if size_bytes > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {limit_mb} MB.",
        )

    safe_name, ext = sanitize_filename(filename)
    ctype = (content_type or "").lower()

    if media_type == "video":
        if ext not in ALLOWED_VIDEO_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported video format '{ext}'. Allowed: {sorted(ALLOWED_VIDEO_EXTENSIONS)}",
            )
        if ctype and not ctype.startswith(ALLOWED_VIDEO_MIME_PREFIXES):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported video MIME type '{ctype}'.",
            )
    elif media_type == "audio":
        if ext not in ALLOWED_AUDIO_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported audio format '{ext}'. Allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}",
            )
        if ctype and not ctype.startswith(ALLOWED_AUDIO_MIME_PREFIXES):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported audio MIME type '{ctype}'.",
            )
    elif media_type == "image":
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported image format '{ext}'. Allowed: {sorted(ALLOWED_IMAGE_EXTENSIONS)}",
            )
        if ctype and not ctype.startswith(ALLOWED_IMAGE_MIME_PREFIXES):
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=f"Unsupported image MIME type '{ctype}'.",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="media_type must be 'video', 'audio', or 'image'.",
        )

    return safe_name, ext


def contains_traditional_vague_expression(text: str) -> bool:
    """Detect whether a cooking instruction contains an informal/vague measurement phrase."""
    lower = (text or "").lower()
    return any(expr in lower for expr in VAGUE_EXPRESSIONS)


def validate_recipe_json(payload: Dict[str, Any]) -> RecipeDocument:
    """
    Validate structured recipe JSON produced by the Strands Agent before persistence.
    Enforces uncertainty guardrails:
    - Low-confidence or unconfirmed ingredients are marked `needs_confirmation = True`.
    - Ingredients without confirmed visual/user quantities keep `estimated_quantity` as
      'Needs confirmation' or None (never invented measurements).
    - Low-confidence ingredients receive 'Uncertain — please confirm'.
    """
    doc = RecipeDocument.model_validate(payload)

    cleaned_ingredients = []
    uncertain_notes: List[str] = list(doc.uncertain_details)

    for item in doc.ingredients:
        if item.confidence in ("low", "uncertain"):
            item.needs_confirmation = True
            if not item.uncertain_label:
                item.uncertain_label = "Uncertain — please confirm"
        if not item.confirmed and (
            item.estimated_quantity is None
            or str(item.estimated_quantity).strip() == ""
            or item.confidence in ("low", "uncertain")
        ):
            item.estimated_quantity = "Needs confirmation"
            item.needs_confirmation = True
            note = f"Exact quantity for {item.name} requires confirmation."
            if note not in uncertain_notes:
                uncertain_notes.append(note)
        cleaned_ingredients.append(item)

    doc.ingredients = cleaned_ingredients
    doc.uncertain_details = list(dict.fromkeys(uncertain_notes))

    for idx, step in enumerate(doc.steps):
        if not step.duration_supported_by_recording:
            step.approximate_duration = None
        if doc.transcript and idx < len(doc.transcript) and not step.original_phrase:
            step.original_phrase = doc.transcript[idx].original_phrase
        if step.ingredients_used and not step.ingredient_used:
            step.ingredient_used = ", ".join(step.ingredients_used)
        elif step.ingredient_used and not step.ingredients_used:
            step.ingredients_used = [s.strip() for s in step.ingredient_used.split(",") if s.strip()]
        if step.visual_source == "none":
            step.visual_cue = ""
            step.visual_reference_url = None

    if doc.traditional_wisdom:
        from app.agents.recipe_agent import deduplicate_wisdom_items

        doc.traditional_wisdom = deduplicate_wisdom_items(doc.traditional_wisdom)

    return doc
