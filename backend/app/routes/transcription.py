"""
Speech-to-Recipe Transcription, Wispr Flow Optional SDK Adapter, and User Editing routes.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, status

from app.models.recipe import (
    RecipeUpdateRequest,
    TranscriptUpdateRequest,
    WisprTranscriptionResponse,
)
from app.services.recipe_service import RecipeService
from app.services.wispr_service import (
    WisprFlowService,
    build_demo_gajar_halwa_transcript,
)

router = APIRouter(prefix="/api/transcription", tags=["Speech-to-Recipe"])
transcribe_router = APIRouter(prefix="/api/transcribe", tags=["Wispr Flow Audio Transcription"])


@router.get("/sample")
async def get_sample_transcript(language: str = Query("Punjabi")):
    """Return clearly labeled sample timestamped cooking phrases in Punjabi, Hindi, or English."""
    return {
        "is_demo": True,
        "language": language,
        "segments": [s.model_dump() for s in build_demo_gajar_halwa_transcript(language)],
    }


@router.put("/{recipe_id}")
async def update_recipe_transcript(recipe_id: str, payload: TranscriptUpdateRequest):
    """
    Allow users to edit transcriptions inside a saved recipe
    while marking edited segments and refreshing Dadi's Secret wisdom.
    """
    service = RecipeService()
    existing = service.get_recipe(recipe_id)
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found.")

    for seg in payload.transcript:
        seg.edited = True
        if seg.confidence == "low":
            seg.confidence = "medium"

    from app.agents.recipe_agent import extract_traditional_wisdom

    has_real_video = bool(
        (existing.video_url or (existing.video_filename and not existing.is_demo))
        and any(f.image_url for f in existing.cooking_timeline)
    )
    updated_wisdom = extract_traditional_wisdom(
        transcript=payload.transcript,
        frames=existing.cooking_timeline,
        ingredients=existing.ingredients,
        language=existing.language,
        is_demo=existing.is_demo,
        has_real_video=has_real_video,
    )

    updated = service.update_recipe(
        recipe_id,
        RecipeUpdateRequest(
            transcript=payload.transcript,
            traditional_wisdom=updated_wisdom,
        ),
    )
    return updated


@transcribe_router.get("/status")
async def get_wispr_status():
    """Return Wispr Flow live dictation support and optional wisprflow-sdk compatibility status."""
    return WisprFlowService().get_sdk_status()


@transcribe_router.post(
    "/{asset_id}",
    response_model=WisprTranscriptionResponse,
)
async def transcribe_uploaded_audio(
    asset_id: str,
    language: str = Query("Punjabi"),
) -> WisprTranscriptionResponse:
    """
    Transcribe an uploaded audio asset using the optional `wisprflow-sdk` adapter.
    Never fabricates transcripts; retains the uploaded recording for retry if the SDK
    is unavailable or unauthenticated.
    """
    return WisprFlowService().transcribe_audio_asset(asset_id=asset_id, language=language)


@transcribe_router.get(
    "/{asset_id}",
    response_model=WisprTranscriptionResponse,
)
async def get_uploaded_audio_transcription(asset_id: str) -> WisprTranscriptionResponse:
    """Retrieve persisted transcription status/result for an uploaded audio asset."""
    return WisprFlowService().get_transcription(asset_id=asset_id)
