"""Mocked Amazon S3 integration tests for Andaaz Se."""

from __future__ import annotations

import io
from unittest.mock import MagicMock, patch

from botocore.exceptions import ClientError, NoCredentialsError
from fastapi.testclient import TestClient

from app.main import app
from app.services.s3_service import S3Service

client = TestClient(app)

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
    b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _client_error(code: str, message: str, http_status: int = 400) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": message},
            "ResponseMetadata": {"HTTPStatusCode": http_status},
        },
        "S3Operation",
    )


def test_unique_s3_object_keys_prevent_overwrites():
    service = S3Service()
    key1 = service.generate_unique_object_key("audio", "dadi_voice.mp3", recipe_id="recipe_123")
    key2 = service.generate_unique_object_key("audio", "dadi_voice.mp3", recipe_id="recipe_123")

    assert key1 != key2
    assert key1.startswith("recipes/recipe_123/audio/")
    assert key1.endswith("_dadi_voice.mp3")


def test_upload_recipe_audio_and_image_to_mocked_private_s3_and_store_metadata():
    # Ensure demo recipe exists to attach media metadata to
    demo = client.post("/api/demo/gajar-halwa").json()
    recipe_id = demo["recipe_id"]

    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = (
        "https://andaaz-se-media-2026-5421.s3.eu-north-1.amazonaws.com/presigned?X-Amz-Signature=mock"
    )

    with (
        patch(
            "app.services.s3_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch.object(S3Service, "_s3_client", return_value=mock_s3),
    ):
        # 1. Upload recipe audio
        audio_resp = client.post(
            "/api/upload/recipe-media",
            data={"media_type": "audio", "recipe_id": recipe_id, "description": "Dadi Punjabi voice clip"},
            files={"file": ("dadi_instructions.mp3", io.BytesIO(b"ID3fake-mp3-bytes"), "audio/mpeg")},
        )
        assert audio_resp.status_code == 201
        audio_asset = audio_resp.json()
        assert audio_asset["storage_mode"] == "aws"
        assert audio_asset["s3_bucket"] == "andaaz-se-media-2026-5421"
        assert audio_asset["s3_region"] == "eu-north-1"
        assert audio_asset["s3_key"].startswith(f"recipes/{recipe_id}/audio/")
        assert audio_asset["media_url"].startswith("https://andaaz-se-media-2026-5421.s3.eu-north-1.amazonaws.com/")

        # 2. Upload recipe image
        img_resp = client.post(
            "/api/upload/recipe-media",
            data={"media_type": "image", "recipe_id": recipe_id, "description": "Halwa kadai photo"},
            files={"file": ("halwa_tray.png", io.BytesIO(VALID_PNG), "image/png")},
        )
        assert img_resp.status_code == 201
        img_asset = img_resp.json()
        assert img_asset["storage_mode"] == "aws"
        assert img_asset["s3_key"].startswith(f"recipes/{recipe_id}/images/")

        # Verify private bucket controls on every put_object call
        assert mock_s3.put_object.call_count == 2
        for call in mock_s3.put_object.call_args_list:
            kwargs = call.kwargs
            assert kwargs["Bucket"] == "andaaz-se-media-2026-5421"
            assert kwargs["ServerSideEncryption"] == "AES256"
            assert "ACL" not in kwargs

        # 3. Verify uploaded object keys & metadata are stored in recipe storage
        recipe_doc = client.get(f"/api/recipes/{recipe_id}").json()
        stored_keys = [a["s3_key"] for a in recipe_doc["media_assets"]]
        assert audio_asset["s3_key"] in stored_keys
        assert img_asset["s3_key"] in stored_keys


def test_recipe_media_validation_and_missing_recipe():
    # Reject invalid audio extension
    bad_audio = client.post(
        "/api/upload/recipe-media",
        data={"media_type": "audio"},
        files={"file": ("script.sh", io.BytesIO(b"#!/bin/sh"), "text/plain")},
    )
    assert bad_audio.status_code == 415

    # Reject corrupted image bytes
    bad_img = client.post(
        "/api/upload/recipe-media",
        data={"media_type": "image"},
        files={"file": ("broken.png", io.BytesIO(b"not-a-png"), "image/png")},
    )
    assert bad_img.status_code == 400

    # Reject unknown recipe_id
    missing_recipe = client.post(
        "/api/upload/recipe-media",
        data={"media_type": "audio", "recipe_id": "nonexistent_recipe_999"},
        files={"file": ("clip.wav", io.BytesIO(b"RIFF....WAVE"), "audio/wav")},
    )
    assert missing_recipe.status_code == 404


def test_s3_aws_error_handling():
    mock_s3 = MagicMock()
    mock_s3.put_object.side_effect = _client_error("AccessDenied", "Access Denied", http_status=403)

    with (
        patch(
            "app.services.s3_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch.object(S3Service, "_s3_client", return_value=mock_s3),
    ):
        resp = client.post(
            "/api/upload/recipe-media",
            data={"media_type": "audio"},
            files={"file": ("voice.mp3", io.BytesIO(b"ID3audio"), "audio/mpeg")},
        )
        assert resp.status_code == 403
        assert "Access denied to private S3 bucket" in resp.json()["detail"]

    # NoSuchBucket -> 404
    mock_s3.put_object.side_effect = _client_error("NoSuchBucket", "The specified bucket does not exist", http_status=404)
    with (
        patch(
            "app.services.s3_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch.object(S3Service, "_s3_client", return_value=mock_s3),
    ):
        resp = client.post(
            "/api/upload/recipe-media",
            data={"media_type": "image"},
            files={"file": ("img.png", io.BytesIO(VALID_PNG), "image/png")},
        )
        assert resp.status_code == 404

    # NoCredentialsError when require_s3=True -> 503
    with patch("app.services.s3_service.check_aws_credentials_available", return_value={"available": False}):
        try:
            S3Service().save_bytes(b"123", "audio", "x.mp3", require_s3=True)
            assert False, "Expected HTTPException when require_s3=True without credentials"
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 503


def test_local_mode_fallback_preserved_when_no_credentials():
    with patch("app.services.s3_service.check_aws_credentials_available", return_value={"available": False}):
        resp = client.post(
            "/api/upload/recipe-media",
            data={"media_type": "audio"},
            files={"file": ("local_voice.wav", io.BytesIO(b"RIFF1234WAVE"), "audio/wav")},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["storage_mode"] == "local"
        assert data["s3_key"] is None
        assert data["media_url"].startswith("/api/media/audio/")


def test_s3_health_check_and_independent_service_status():
    mock_s3 = MagicMock()
    mock_s3.head_bucket.return_value = {}
    mock_s3.get_public_access_block.return_value = {
        "PublicAccessBlockConfiguration": {
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        }
    }

    with (
        patch(
            "app.services.s3_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch(
            "app.config.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch.object(S3Service, "_s3_client", return_value=mock_s3),
    ):
        s3_health = client.get("/api/health/s3")
        assert s3_health.status_code == 200
        body = s3_health.json()
        assert body["status"] == "connected"
        assert body["bucket"] == "andaaz-se-media-2026-5421"
        assert body["region"] == "eu-north-1"
        assert body["private_bucket"] is True
        assert body["public_access_blocked"] is True

        # Ensure /api/health does NOT falsely mark Bedrock or DynamoDB as live
        overall = client.get("/api/health").json()
        assert overall["services"]["s3"]["status"] == "ready"
        assert overall["services"]["bedrock"]["status"] == "disabled"
        assert overall["services"]["bedrock"]["configured"] is False
        assert "transcribe" not in overall["services"]
        assert overall["services"]["dynamodb"]["status"] == "local_json_store"

    # Mocked S3 error on health check -> 503
    mock_s3.head_bucket.side_effect = _client_error("NoSuchBucket", "No such bucket", http_status=404)
    with (
        patch(
            "app.services.s3_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "shared-credentials-file"},
        ),
        patch.object(S3Service, "_s3_client", return_value=mock_s3),
    ):
        err_health = client.get("/api/health/s3")
        assert err_health.status_code == 503
        assert err_health.json()["status"] == "error"
        assert err_health.json()["error_code"] == "NoSuchBucket"
