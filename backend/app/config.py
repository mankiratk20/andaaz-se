"""
Application configuration and runtime AWS capability detection for Andaaz Se.

Supports two explicit modes:
- `local`: Local file storage and clearly labeled sample/heuristic fallback when AWS
  credentials or services are unavailable.
- `aws`: Real Amazon S3, Amazon Transcribe, Amazon Bedrock, Strands Agents, DynamoDB,
  and CloudWatch integration using IAM roles or local AWS profiles/environment variables.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed environment settings loaded from `.env` or environment variables."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Andaaz Se API"
    app_version: str = "1.0.0"
    app_mode: str = Field(default="local", description="'local' or 'aws'")

    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    local_storage_dir: str = "./storage"
    max_video_size_mb: int = 250
    max_audio_size_mb: int = 50
    max_image_size_mb: int = 15

    aws_region: str = "eu-north-1"
    enable_s3: bool = True
    s3_bucket_name: str = "andaaz-se-media-2026-5421"
    s3_presign_expiry_seconds: int = 900

    enable_dynamodb: bool = False
    dynamodb_recipes_table: str = "andaaz_se_recipes"
    dynamodb_jobs_table: str = "andaaz_se_processing_jobs"
    dynamodb_ingredients_table: str = "andaaz_se_ingredient_analyses"

    enable_wispr_flow_sdk: bool = False
    enable_local_whisper: bool = True
    whisper_model_size: str = "base"
    whisper_model_dir: str = "./whisper_models"
    enable_bedrock: bool = False
    bedrock_model_id: str = ""
    bedrock_text_model_id: str = ""

    cloudwatch_log_group: str = "/aws/andaaz-se/backend"
    enable_cloudwatch_logs: bool = False

    @property
    def is_aws_mode(self) -> bool:
        return self.app_mode.strip().lower() == "aws"

    @property
    def is_s3_enabled(self) -> bool:
        return (self.enable_s3 or self.is_aws_mode) and bool(self.s3_bucket_name.strip())

    @property
    def is_bedrock_enabled(self) -> bool:
        return False

    @property
    def is_dynamodb_enabled(self) -> bool:
        return self.enable_dynamodb or self.is_aws_mode

    @property
    def storage_path(self) -> Path:
        raw = Path(self.local_storage_dir)
        if not raw.is_absolute():
            raw = (BASE_DIR / raw).resolve()
        raw.mkdir(parents=True, exist_ok=True)
        for sub in ("videos", "images", "audio", "frames", "transcripts", "db"):
            (raw / sub).mkdir(parents=True, exist_ok=True)
        return raw

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_video_bytes(self) -> int:
        return self.max_video_size_mb * 1024 * 1024

    @property
    def max_audio_bytes(self) -> int:
        return self.max_audio_size_mb * 1024 * 1024

    @property
    def max_image_bytes(self) -> int:
        return self.max_image_size_mb * 1024 * 1024


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def check_aws_credentials_available() -> Dict[str, Any]:
    """
    Safely check whether Boto3 can resolve AWS credentials without hardcoding secrets.
    Never exposes access keys or secrets in the returned payload.
    """
    try:
        import boto3
        from botocore.exceptions import BotoCoreError, NoCredentialsError

        session = boto3.Session(region_name=get_settings().aws_region)
        creds = session.get_credentials()
        if creds is None:
            return {
                "available": False,
                "reason": "No AWS credentials found in environment, AWS profile, or IAM role.",
            }
        frozen = creds.get_frozen_credentials()
        has_access_key = bool(frozen and frozen.access_key)
        return {
            "available": has_access_key,
            "region": session.region_name,
            "method": getattr(creds, "method", "unknown"),
            "reason": None if has_access_key else "Resolved credential object is empty.",
        }
    except (ImportError, BotoCoreError, NoCredentialsError) as exc:
        return {"available": False, "reason": str(exc)}
    except Exception as exc:  # pragma: no cover - defensive guard
        return {"available": False, "reason": str(exc)}


def check_strands_available() -> Dict[str, Any]:
    """Check whether the strands-agents SDK is installed."""
    try:
        import strands  # noqa: F401

        return {"installed": True, "package": "strands-agents"}
    except ImportError as exc:
        return {"installed": False, "reason": str(exc)}


def check_ffmpeg_available() -> Dict[str, Any]:
    """Check for system ffmpeg binary or imageio-ffmpeg bundled binary."""
    import shutil

    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return {"available": True, "provider": "system", "path": system_ffmpeg}
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        return {"available": True, "provider": "imageio-ffmpeg", "path": exe}
    except Exception as exc:
        return {"available": False, "provider": None, "reason": str(exc)}


def check_wispr_sdk_available() -> Dict[str, Any]:
    """Check whether the optional unofficial `wisprflow-sdk` package is installed."""
    import importlib.util
    import sys

    spec = importlib.util.find_spec("wisprflow_sdk")
    return {
        "installed": spec is not None,
        "package": "wisprflow-sdk",
        "python_compatible": sys.version_info >= (3, 9),
        "unofficial": True,
    }


def check_whisper_available() -> Dict[str, Any]:
    """Check whether offline `faster-whisper` video transcription is available."""
    import importlib.util

    settings = get_settings()
    installed = importlib.util.find_spec("faster_whisper") is not None
    return {
        "enabled": settings.enable_local_whisper,
        "installed": installed,
        "model": settings.whisper_model_size,
        "status": "ready_offline" if (settings.enable_local_whisper and installed) else "unavailable",
    }


def get_runtime_capabilities() -> Dict[str, Any]:
    """
    Return honest, transparent runtime integration status for the frontend and /api/health.
    Reports each service independently so S3 connectivity never falsely marks
    Bedrock or DynamoDB as live.
    """
    settings = get_settings()
    aws_creds = check_aws_credentials_available()
    strands_info = check_strands_available()
    ffmpeg_info = check_ffmpeg_available()
    wispr_info = check_wispr_sdk_available()

    creds_ok = aws_creds.get("available", False)
    s3_active = settings.is_s3_enabled and creds_ok
    bedrock_active = settings.is_bedrock_enabled and creds_ok
    dynamodb_active = settings.is_dynamodb_enabled and creds_ok
    cloudwatch_active = (settings.is_aws_mode and settings.enable_cloudwatch_logs) and creds_ok

    if settings.is_aws_mode and creds_ok:
        effective_mode = "aws"
    elif s3_active:
        effective_mode = "hybrid_local_s3"
    else:
        effective_mode = "local"

    return {
        "configured_mode": "aws" if settings.is_aws_mode else "local",
        "effective_mode": effective_mode,
        "aws_credentials": aws_creds,
        "services": {
            "s3": {
                "status": "ready" if s3_active else ("disabled" if not settings.is_s3_enabled else "local_storage"),
                "configured": settings.is_s3_enabled,
                "bucket": settings.s3_bucket_name,
                "region": settings.aws_region,
                "private_bucket": True,
                "health_endpoint": "/api/health/s3",
            },
            "wispr_flow": {
                "status": (
                    "sdk_ready"
                    if (settings.enable_wispr_flow_sdk and wispr_info.get("installed"))
                    else "live_dictation_only"
                ),
                "live_dictation": "windows_os_focus",
                "sdk_enabled": settings.enable_wispr_flow_sdk,
                **wispr_info,
            },
            "bedrock": {
                "status": "disabled",
                "configured": False,
                "model_id": None,
            },
            "strands_agents": {
                "status": "local_deterministic_orchestration",
                "installed": strands_info.get("installed", False),
                "package": "strands-agents",
            },
            "dynamodb": {
                "status": "connected" if dynamodb_active else "local_json_store",
                "configured": settings.is_dynamodb_enabled,
                "recipes_table": settings.dynamodb_recipes_table,
            },
            "cloudwatch": {
                "status": "enabled" if cloudwatch_active else "local_structured_logs",
                "log_group": settings.cloudwatch_log_group,
            },
            "ffmpeg": ffmpeg_info,
            "video_transcription": check_whisper_available(),
        },
        "setup_hint": (
            f"Private Amazon S3 bucket '{settings.s3_bucket_name}' ({settings.aws_region}) is active; "
            "recipes are generated from your spoken/dictated instructions and FFmpeg-extracted video frames."
            if s3_active
            else "Running in LOCAL MODE. Live voice dictation works via Wispr Flow on Windows; configure AWS CLI credentials for private S3 uploads."
        ),
    }
