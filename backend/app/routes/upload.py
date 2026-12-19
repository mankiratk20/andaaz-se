"""
Media upload, presigned S3 URL generation, and secure local media serving routes.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from fastapi.responses import FileResponse

from app.config import get_settings
from app.models.recipe import PresignRequest, RecipeMediaAsset, RecipeUpdateRequest, UploadResponse
from app.services.bedrock_service import BedrockService
from app.services.recipe_service import RecipeService
from app.services.s3_service import S3Service
from app.services.video_service import VideoService
from app.utils.logger import get_logger
from app.utils.validators import sanitize_filename, validate_media_upload

router = APIRouter(prefix="/api", tags=["Media Upload"])
logger = get_logger(__name__)

ALLOWED_MEDIA_FOLDERS = {"videos", "images", "frames", "audio"}

_FOLDER_BY_MEDIA_TYPE = {
    "video": "videos",
    "audio": "audio",
    "image": "images",
}


def _max_bytes_for_media_type(media_type: str) -> int:
    settings = get_settings()
    if media_type == "video":
        return settings.max_video_bytes
    if media_type == "audio":
        return settings.max_audio_bytes
    return settings.max_image_bytes


@router.post("/upload", response_model=UploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_media(
    file: UploadFile = File(...),
    media_type: Literal["video", "audio", "image"] = Form("video"),
    recipe_id: Optional[str] = Form(default=None),
) -> UploadResponse:
    """
    Upload a cooking video, audio file, or ingredient image.
    Validates file type & size, saves locally and uploads to private S3 when enabled.
    """
    raw_bytes = await file.read()
    max_bytes = _max_bytes_for_media_type(media_type)
    default_ext = "mp4" if media_type == "video" else ("mp3" if media_type == "audio" else "jpg")

    safe_name, ext = validate_media_upload(
        filename=file.filename or f"upload.{default_ext}",
        content_type=file.content_type,
        size_bytes=len(raw_bytes),
        media_type=media_type,
        max_bytes=max_bytes,
    )
    if media_type == "image":
        BedrockService._validate_image_bytes(raw_bytes)

    folder = _FOLDER_BY_MEDIA_TYPE[media_type]
    saved = S3Service().save_bytes(
        data=raw_bytes,
        folder=folder,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        recipe_id=recipe_id,
    )

    metadata = {"extension": ext}
    if media_type == "video":
        duration = VideoService().probe_duration(Path(saved["local_path"]))
        if duration is not None:
            metadata["duration_seconds"] = round(duration, 2)

    media_id = f"{media_type}_{uuid.uuid4().hex[:10]}"
    logger.info(f"Uploaded {media_type} '{safe_name}' ({len(raw_bytes)} bytes) mode={saved['storage_mode']}")

    return UploadResponse(
        media_id=media_id,
        media_type=media_type,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw_bytes),
        storage_mode=saved["storage_mode"],
        s3_bucket=saved.get("s3_bucket"),
        s3_key=saved.get("s3_key"),
        s3_region=saved.get("s3_region"),
        recipe_id=recipe_id,
        media_url=saved["media_url"],
        metadata=metadata,
    )


@router.post("/upload/recipe-media", response_model=RecipeMediaAsset, status_code=status.HTTP_201_CREATED)
async def upload_recipe_media(
    file: UploadFile = File(...),
    media_type: Literal["audio", "image"] = Form(...),
    recipe_id: Optional[str] = Form(default=None),
    description: str = Form(default=""),
) -> RecipeMediaAsset:
    """
    Secure endpoint for uploading recipe audio and image files to private S3
    (`andaaz-se-media-2026-5421` in `eu-north-1`) or local fallback storage.
    When `recipe_id` is provided, stores the S3 object key and metadata in recipe storage.
    """
    recipe_service = RecipeService()
    existing_recipe = None
    if recipe_id:
        existing_recipe = recipe_service.get_recipe(recipe_id)
        if not existing_recipe:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Recipe '{recipe_id}' not found.",
            )

    raw_bytes = await file.read()
    max_bytes = _max_bytes_for_media_type(media_type)
    default_ext = "mp3" if media_type == "audio" else "jpg"

    safe_name, _ = validate_media_upload(
        filename=file.filename or f"recipe_{media_type}.{default_ext}",
        content_type=file.content_type,
        size_bytes=len(raw_bytes),
        media_type=media_type,
        max_bytes=max_bytes,
    )
    if media_type == "image":
        BedrockService._validate_image_bytes(raw_bytes)

    folder = _FOLDER_BY_MEDIA_TYPE[media_type]
    s3_service = S3Service()
    saved = s3_service.save_bytes(
        data=raw_bytes,
        folder=folder,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        recipe_id=recipe_id,
    )

    asset = RecipeMediaAsset(
        asset_id=f"asset_{uuid.uuid4().hex[:10]}",
        recipe_id=recipe_id,
        media_type=media_type,
        filename=safe_name,
        content_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw_bytes),
        storage_mode=saved["storage_mode"],
        s3_bucket=saved.get("s3_bucket"),
        s3_key=saved.get("s3_key"),
        s3_region=saved.get("s3_region"),
        media_url=saved["media_url"],
        description=description.strip(),
    )
    s3_service.save_media_asset(asset)

    if existing_recipe is not None:
        updated_assets = list(existing_recipe.media_assets) + [asset]
        patch = RecipeUpdateRequest()
        existing_recipe.media_assets = updated_assets
        if media_type == "image" and not existing_recipe.thumbnail_url:
            existing_recipe.thumbnail_url = asset.media_url
        recipe_service.save_recipe(existing_recipe)
        _ = patch

    logger.info(
        f"Uploaded recipe {media_type} asset={asset.asset_id} recipe_id={recipe_id} "
        f"mode={asset.storage_mode} s3_key={asset.s3_key}"
    )
    return asset


@router.post("/upload/presign")
async def create_presigned_upload(req: PresignRequest):
    """
    Generate a short-lived S3 presigned PUT URL when S3 is active,
    or return the local upload instruction in local mode.
    """
    safe_name, _ = sanitize_filename(req.filename)
    folder = _FOLDER_BY_MEDIA_TYPE[req.media_type]
    max_bytes = _max_bytes_for_media_type(req.media_type)
    validate_media_upload(
        filename=req.filename,
        content_type=req.content_type,
        size_bytes=1024,
        media_type=req.media_type,
        max_bytes=max_bytes,
    )
    return S3Service().create_presigned_put_url(
        folder=folder,
        filename=safe_name,
        content_type=req.content_type,
        recipe_id=req.recipe_id,
    )


@router.get("/media/{folder}/{filename}")
async def serve_local_media(folder: str, filename: str):
    """
    Serve locally stored videos, audio, ingredient images, and extracted frames safely.
    Prevents directory traversal by checking folder allowlist and resolving paths.
    """
    if folder not in ALLOWED_MEDIA_FOLDERS:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invalid media folder.")

    settings = get_settings()
    base_dir = (settings.storage_path / folder).resolve()
    target = (base_dir / Path(filename).name).resolve()

    if base_dir not in target.parents or not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")

    return FileResponse(path=str(target))
