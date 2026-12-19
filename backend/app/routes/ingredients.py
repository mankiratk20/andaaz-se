"""
AI Ingredient Recognition & User Confirmation routes.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status

from app.config import get_settings
from app.models.recipe import (
    IngredientAnalysisResponse,
    IngredientConfirmationRequest,
)
from app.services.ingredient_service import IngredientService
from app.services.s3_service import StorageService
from app.utils.validators import validate_media_upload

router = APIRouter(prefix="/api/ingredients", tags=["Ingredient Recognition"])


@router.post("/analyze", response_model=IngredientAnalysisResponse)
async def analyze_ingredients(
    file: Optional[UploadFile] = File(default=None),
    source_type: str = Form("image"),
    context_hint: str = Form(""),
    use_sample_image: bool = Form(False),
) -> IngredientAnalysisResponse:
    """
    Analyze an uploaded ingredient image or cooking video using Amazon Bedrock multimodal
    inference (or clearly labeled local sample fallback when AWS credentials are unavailable).
    """
    service = IngredientService()
    settings = get_settings()
    storage = StorageService()

    if use_sample_image or file is None:
        return service.analyze_image(
            image_bytes=b"",
            filename="sample_gajar_halwa_ingredients.jpg",
            content_type="image/jpeg",
            preview_url=None,
            context_hint=context_hint or "Demo ingredient tray for Gajar Ka Halwa",
            source_type="sample",
            allow_sample_fallback=True,
        )

    raw_bytes = await file.read()
    is_video = source_type == "video" or (file.content_type or "").startswith("video/")

    if is_video:
        safe_name, _ = validate_media_upload(
            filename=file.filename or "cooking.mp4",
            content_type=file.content_type,
            size_bytes=len(raw_bytes),
            media_type="video",
            max_bytes=settings.max_video_bytes,
        )
        saved = storage.save_bytes(
            data=raw_bytes,
            folder="videos",
            filename=safe_name,
            content_type=file.content_type or "video/mp4",
        )
        return service.analyze_video_for_ingredients(
            video_path=Path(saved["local_path"]),
            context_hint=context_hint,
        )

    safe_name, _ = validate_media_upload(
        filename=file.filename or "ingredients.jpg",
        content_type=file.content_type,
        size_bytes=len(raw_bytes),
        media_type="image",
        max_bytes=settings.max_image_bytes,
    )
    saved = storage.save_bytes(
        data=raw_bytes,
        folder="images",
        filename=safe_name,
        content_type=file.content_type or "image/jpeg",
    )
    return service.analyze_image(
        image_bytes=raw_bytes,
        filename=safe_name,
        content_type=file.content_type,
        preview_url=saved["media_url"],
        context_hint=context_hint,
        source_type="image",
    )


@router.post("/manual", response_model=IngredientAnalysisResponse, status_code=status.HTTP_201_CREATED)
async def save_manual_ingredients(
    payload: IngredientConfirmationRequest,
) -> IngredientAnalysisResponse:
    """Persist a manually curated or edited ingredient list directly."""
    return IngredientService().create_manual_list(
        ingredients=payload.ingredients,
        notes=payload.notes,
    )


@router.get("", response_model=List[IngredientAnalysisResponse])
async def list_ingredient_analyses() -> List[IngredientAnalysisResponse]:
    """List recent ingredient recognition sessions."""
    return IngredientService().list_analyses()


@router.get("/{analysis_id}", response_model=IngredientAnalysisResponse)
async def get_ingredient_analysis(analysis_id: str) -> IngredientAnalysisResponse:
    """Retrieve a specific ingredient recognition analysis."""
    doc = IngredientService().get_analysis(analysis_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    return doc


@router.put("/{analysis_id}", response_model=IngredientAnalysisResponse)
async def confirm_ingredient_analysis(
    analysis_id: str,
    payload: IngredientConfirmationRequest,
) -> IngredientAnalysisResponse:
    """
    Save user edits, confirmations, removals, or manually added ingredients.
    """
    updated = IngredientService().confirm_ingredients(
        analysis_id=analysis_id,
        ingredients=payload.ingredients,
        notes=payload.notes,
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found.")
    return updated
