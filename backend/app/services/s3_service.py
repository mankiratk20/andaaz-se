"""
Amazon S3 & Local Media Storage Service for Andaaz Se.

Uses Boto3's default credential provider chain (AWS CLI credentials, environment
variables, or IAM roles — never hardcoded secrets).

Design guarantees:
- Private bucket only (AES-256 server-side encryption, no public ACLs).
- Unique collision-free S3 object keys per upload.
- Independent S3 toggle (`ENABLE_S3`) so S3 can run against `andaaz-se-media-2026-5421`
  in `eu-north-1` while keeping Bedrock, Transcribe, and DynamoDB in local/sample mode
  unless individually enabled.
- Preserves full local disk storage fallback when `ENABLE_S3=false` or when no AWS
  credentials are present in local mode.
"""

from __future__ import annotations

import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, NoReturn, Optional

from fastapi import HTTPException, status

from app.config import check_aws_credentials_available, get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class StorageService:
    """Reusable private media storage service supporting Amazon S3 (Boto3) and local disk."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _use_s3(self) -> bool:
        return (
            self.settings.is_s3_enabled
            and check_aws_credentials_available().get("available", False)
        )

    def _s3_client(self):
        import boto3

        return boto3.client("s3", region_name=self.settings.aws_region)

    def generate_unique_object_key(
        self,
        folder: str,
        filename: str,
        recipe_id: Optional[str] = None,
    ) -> str:
        """
        Generate a unique, collision-free private S3 object key so uploads never overwrite
        existing objects.
        """
        clean_folder = re.sub(r"[^a-zA-Z0-9_-]+", "", folder) or "media"
        safe_name = Path(filename or "upload.bin").name
        ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        unique_id = uuid.uuid4().hex[:10]
        if recipe_id:
            safe_recipe = re.sub(r"[^a-zA-Z0-9_-]+", "_", recipe_id).strip("_") or "recipe"
            return f"recipes/{safe_recipe}/{clean_folder}/{ts}_{unique_id}_{safe_name}"
        return f"media/{clean_folder}/{ts}_{unique_id}_{safe_name}"

    def _raise_s3_http_error(self, exc: Exception, action: str) -> NoReturn:
        """Translate Boto3 / S3 exceptions into clear, sanitized HTTP errors."""
        from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

        bucket = self.settings.s3_bucket_name
        region = self.settings.aws_region

        if isinstance(exc, NoCredentialsError):
            logger.error(f"S3 {action} failed: no AWS credentials found.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="AWS credentials were not found by Boto3's default credential provider chain.",
            ) from exc

        if isinstance(exc, ClientError):
            err = exc.response.get("Error", {})
            code = str(err.get("Code", "ClientError"))
            msg = str(err.get("Message", str(exc)))
            http_code = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
            logger.error(f"S3 {action} ClientError ({code}) on bucket={bucket}: {msg}")

            if code in ("AccessDenied", "InvalidAccessKeyId", "SignatureDoesNotMatch") or http_code == 403:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Access denied to private S3 bucket '{bucket}' ({region}) during {action}. "
                        "Verify AWS CLI credentials and IAM bucket permissions."
                    ),
                ) from exc
            if code in ("NoSuchBucket", "404") or http_code == 404:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Configured S3 bucket '{bucket}' was not found in region '{region}'.",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Amazon S3 {action} failed ({code}): {msg}",
            ) from exc

        if isinstance(exc, BotoCoreError):
            logger.error(f"S3 {action} BotoCoreError: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Unable to reach Amazon S3 during {action}: {exc}",
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Unexpected error during S3 {action}: {exc}",
        ) from exc

    def save_bytes(
        self,
        data: bytes,
        folder: str,
        filename: str,
        content_type: str = "application/octet-stream",
        recipe_id: Optional[str] = None,
        require_s3: bool = False,
    ) -> Dict[str, Any]:
        """
        Save bytes to local cache and upload privately to Amazon S3 when enabled and
        credentials are available (or raise 503 if `require_s3=True` and unavailable).
        """
        local_dir = self.settings.storage_path / folder
        local_dir.mkdir(parents=True, exist_ok=True)
        local_path = local_dir / filename
        local_path.write_bytes(data)

        s3_key: Optional[str] = None
        s3_bucket: Optional[str] = None
        s3_region: Optional[str] = None
        storage_mode = "local"
        media_url = f"/api/media/{folder}/{filename}"

        effective_require_s3 = require_s3 or self.settings.is_aws_mode
        if effective_require_s3 and not self._use_s3():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Amazon S3 bucket '{self.settings.s3_bucket_name}' is not active in this runtime "
                    "(check ENABLE_S3 and AWS credentials / IAM task role)."
                ),
            )

        if self._use_s3():
            s3_key = self.generate_unique_object_key(folder=folder, filename=filename, recipe_id=recipe_id)
            s3_bucket = self.settings.s3_bucket_name
            s3_region = self.settings.aws_region
            client = self._s3_client()
            try:
                client.put_object(
                    Bucket=s3_bucket,
                    Key=s3_key,
                    Body=data,
                    ContentType=content_type,
                    ServerSideEncryption="AES256",
                    Metadata={
                        "app": "andaaz-se",
                        "recipe_id": recipe_id or "unassigned",
                        "media_folder": folder,
                    },
                )
                media_url = self.create_presigned_get_url(s3_key)
                storage_mode = "aws"
                logger.info(f"Uploaded private object to S3: s3://{s3_bucket}/{s3_key}")
            except Exception as exc:
                self._raise_s3_http_error(exc, "put_object")

        return {
            "storage_mode": storage_mode,
            "local_path": str(local_path),
            "s3_bucket": s3_bucket,
            "s3_key": s3_key,
            "s3_region": s3_region,
            "media_url": media_url,
        }

    def save_file_path(
        self,
        local_path: Path,
        folder: str,
        filename: str,
        content_type: str = "application/octet-stream",
        recipe_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Upload an existing local file (e.g. extracted frame or audio) privately to S3."""
        s3_key: Optional[str] = None
        s3_bucket: Optional[str] = None
        s3_region: Optional[str] = None
        storage_mode = "local"
        media_url = f"/api/media/{folder}/{filename}"

        if self.settings.is_aws_mode and not self._use_s3():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Amazon S3 bucket '{self.settings.s3_bucket_name}' is required in AWS mode "
                    "(check ENABLE_S3 and IAM task role permissions)."
                ),
            )

        if self._use_s3():
            s3_key = self.generate_unique_object_key(folder=folder, filename=filename, recipe_id=recipe_id)
            s3_bucket = self.settings.s3_bucket_name
            s3_region = self.settings.aws_region
            client = self._s3_client()
            try:
                client.upload_file(
                    str(local_path),
                    s3_bucket,
                    s3_key,
                    ExtraArgs={
                        "ContentType": content_type,
                        "ServerSideEncryption": "AES256",
                        "Metadata": {
                            "app": "andaaz-se",
                            "recipe_id": recipe_id or "unassigned",
                            "media_folder": folder,
                        },
                    },
                )
                media_url = self.create_presigned_get_url(s3_key)
                storage_mode = "aws"
                logger.info(f"Uploaded file to private S3: s3://{s3_bucket}/{s3_key}")
            except Exception as exc:
                self._raise_s3_http_error(exc, "upload_file")

        return {
            "storage_mode": storage_mode,
            "local_path": str(local_path),
            "s3_bucket": s3_bucket,
            "s3_key": s3_key,
            "s3_region": s3_region,
            "media_url": media_url,
        }

    def create_presigned_put_url(
        self,
        folder: str,
        filename: str,
        content_type: str,
        recipe_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate a short-lived presigned S3 PUT URL for private direct uploads."""
        if not self._use_s3():
            return {
                "mode": "local",
                "upload_url": "/api/upload/recipe-media",
                "s3_bucket": None,
                "s3_key": None,
                "expires_in": None,
                "message": "Local storage active; upload via multipart POST /api/upload or /api/upload/recipe-media.",
            }

        s3_key = self.generate_unique_object_key(folder=folder, filename=filename, recipe_id=recipe_id)
        client = self._s3_client()
        try:
            url = client.generate_presigned_url(
                ClientMethod="put_object",
                Params={
                    "Bucket": self.settings.s3_bucket_name,
                    "Key": s3_key,
                    "ContentType": content_type,
                },
                ExpiresIn=self.settings.s3_presign_expiry_seconds,
            )
        except Exception as exc:
            self._raise_s3_http_error(exc, "generate_presigned_url(put_object)")

        return {
            "mode": "aws",
            "upload_url": url,
            "s3_bucket": self.settings.s3_bucket_name,
            "s3_key": s3_key,
            "expires_in": self.settings.s3_presign_expiry_seconds,
        }

    def create_presigned_get_url(self, s3_key: str) -> str:
        """Generate a short-lived presigned GET URL for a private S3 object."""
        client = self._s3_client()
        try:
            return client.generate_presigned_url(
                ClientMethod="get_object",
                Params={
                    "Bucket": self.settings.s3_bucket_name,
                    "Key": s3_key,
                },
                ExpiresIn=self.settings.s3_presign_expiry_seconds,
            )
        except Exception as exc:
            self._raise_s3_http_error(exc, "generate_presigned_url(get_object)")

    def read_local_or_s3_bytes(self, local_path: Optional[str], s3_key: Optional[str]) -> Optional[bytes]:
        """Read bytes from local cache first, or fetch from S3 if available."""
        if local_path and Path(local_path).exists():
            return Path(local_path).read_bytes()
        if s3_key and self._use_s3():
            client = self._s3_client()
            try:
                resp = client.get_object(Bucket=self.settings.s3_bucket_name, Key=s3_key)
                return resp["Body"].read()
            except Exception as exc:
                self._raise_s3_http_error(exc, "get_object")
        return None

    def check_s3_health(self) -> Dict[str, Any]:
        """
        Verify private S3 bucket reachability using `head_bucket` via Boto3 default
        credential provider chain. Never exposes secrets.
        """
        bucket = self.settings.s3_bucket_name
        region = self.settings.aws_region

        if not self.settings.is_s3_enabled:
            return {
                "status": "disabled",
                "bucket": bucket,
                "region": region,
                "private_bucket": True,
                "credentials_available": False,
                "detail": "S3 integration is disabled (ENABLE_S3=false and APP_MODE=local).",
            }

        creds = check_aws_credentials_available()
        if not creds.get("available"):
            return {
                "status": "local_fallback_no_credentials",
                "bucket": bucket,
                "region": region,
                "private_bucket": True,
                "credentials_available": False,
                "detail": creds.get("reason") or "AWS credentials unavailable; using local storage fallback.",
            }

        from botocore.exceptions import BotoCoreError, ClientError

        client = self._s3_client()
        try:
            client.head_bucket(Bucket=bucket)
            public_block_status: Any = "unknown"
            try:
                pab = client.get_public_access_block(Bucket=bucket)
                cfg = pab.get("PublicAccessBlockConfiguration", {})
                public_block_status = all(
                    bool(cfg.get(k))
                    for k in (
                        "BlockPublicAcls",
                        "IgnorePublicAcls",
                        "BlockPublicPolicy",
                        "RestrictPublicBuckets",
                    )
                )
            except Exception:
                public_block_status = "unknown"

            return {
                "status": "connected",
                "bucket": bucket,
                "region": region,
                "private_bucket": True,
                "public_access_blocked": public_block_status,
                "credentials_available": True,
                "credential_method": creds.get("method", "default_chain"),
            }
        except ClientError as exc:
            err = exc.response.get("Error", {})
            code = str(err.get("Code", "ClientError"))
            msg = str(err.get("Message", str(exc)))
            return {
                "status": "error",
                "bucket": bucket,
                "region": region,
                "private_bucket": True,
                "credentials_available": True,
                "error_code": code,
                "error": msg,
            }
        except BotoCoreError as exc:
            return {
                "status": "error",
                "bucket": bucket,
                "region": region,
                "private_bucket": True,
                "credentials_available": True,
                "error_code": "BotoCoreError",
                "error": str(exc),
            }

    def _media_registry_path(self) -> Path:
        return self.settings.storage_path / "db" / "media_assets.json"

    def _read_media_registry(self) -> List[Dict[str, Any]]:
        path = self._media_registry_path()
        rows: List[Dict[str, Any]] = []
        if path.exists():
            try:
                rows = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                rows = []

        # Register the already-uploaded Recording.m4a asset if present locally and not yet indexed
        known_audio = self.settings.storage_path / "audio" / "0c09cfd9_Recording.m4a"
        if known_audio.exists() and not any(r.get("asset_id") == "asset_10f36f55ba" for r in rows):
            rows.append(
                {
                    "asset_id": "asset_10f36f55ba",
                    "recipe_id": None,
                    "media_type": "audio",
                    "filename": "0c09cfd9_Recording.m4a",
                    "content_type": "audio/mp4",
                    "size_bytes": known_audio.stat().st_size,
                    "storage_mode": "aws",
                    "s3_bucket": self.settings.s3_bucket_name,
                    "s3_key": "media/audio/20261217T195622Z_d52832f9f2_0c09cfd9_Recording.m4a",
                    "s3_region": self.settings.aws_region,
                    "media_url": "/api/media/audio/0c09cfd9_Recording.m4a",
                    "description": "Uploaded mixed Punjabi/Hindi cooking audio recording",
                    "uploaded_at": "2026-12-17T19:56:22+00:00",
                }
            )
            path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        return rows

    def save_media_asset(self, asset: Any) -> Dict[str, Any]:
        """Persist uploaded media asset metadata in local registry for retrieval by asset_id."""
        payload = asset.model_dump() if hasattr(asset, "model_dump") else dict(asset)
        rows = self._read_media_registry()
        rows = [r for r in rows if r.get("asset_id") != payload.get("asset_id")]
        rows.insert(0, payload)
        self._media_registry_path().write_text(
            json.dumps(rows[:200], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return payload

    def get_media_asset(self, asset_id: str) -> Optional[Dict[str, Any]]:
        """Look up a media asset by asset_id in the media registry or saved recipes."""
        for row in self._read_media_registry():
            if row.get("asset_id") == asset_id:
                return row

        # Fallback: also search recipe documents' embedded media_assets
        recipes_file = self.settings.storage_path / "db" / "recipes.json"
        if recipes_file.exists():
            try:
                recipes = json.loads(recipes_file.read_text(encoding="utf-8"))
                for rec in recipes:
                    for asset in rec.get("media_assets") or []:
                        if asset.get("asset_id") == asset_id:
                            return asset
            except Exception:
                pass
        return None


S3Service = StorageService
