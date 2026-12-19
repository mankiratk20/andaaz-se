"""Tests for Wispr Flow live dictation, optional wisprflow-sdk adapter, and S3 retention."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.services.s3_service import S3Service
from app.services.wispr_service import WisprFlowService

client = TestClient(app)


def _register_test_audio(asset_id: str) -> None:
    S3Service().save_media_asset(
        {
            "asset_id": asset_id,
            "recipe_id": None,
            "media_type": "audio",
            "filename": "0c09cfd9_Recording.m4a",
            "content_type": "audio/mp4",
            "size_bytes": 239040,
            "storage_mode": "aws",
            "s3_bucket": "andaaz-se-media-2026-5421",
            "s3_key": "media/audio/20261217T195622Z_d52832f9f2_0c09cfd9_Recording.m4a",
            "s3_region": "eu-north-1",
            "media_url": "/api/media/audio/0c09cfd9_Recording.m4a",
            "description": "Test audio recording",
            "uploaded_at": "2026-12-18T10:00:00+00:00",
        }
    )


def _cleanup_transcription(asset_id: str) -> None:
    svc = WisprFlowService()
    records = svc._read_records()
    if asset_id in records:
        records.pop(asset_id, None)
        svc._write_records(records)


def test_amazon_transcribe_removed_and_wispr_status_reported():
    health = client.get("/api/health").json()
    assert "transcribe" not in health["services"]
    assert "wispr_flow" in health["services"]
    assert health["services"]["wispr_flow"]["live_dictation"] == "windows_os_focus"
    assert health["services"]["s3"]["configured"] is True

    status_resp = client.get("/api/transcribe/status")
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert body["live_dictation"]["supported"] is True
    assert body["uploaded_audio_sdk"]["auto_patch_disabled"] is True


def test_uploaded_audio_retains_recording_when_sdk_disabled_or_missing_or_unauthenticated():
    asset_id = "asset_wispr_err_01"
    _register_test_audio(asset_id)
    _cleanup_transcription(asset_id)

    # 1. Disabled in config (default ENABLE_WISPR_FLOW_SDK=false) -> 503, retains recording, no fake transcript
    resp_disabled = client.post(f"/api/transcribe/{asset_id}")
    assert resp_disabled.status_code == 503
    assert "retained" in resp_disabled.json()["detail"].lower()

    saved_state = client.get(f"/api/transcribe/{asset_id}").json()
    assert saved_state["status"] == "FAILED"
    assert saved_state["recording_retained"] is True
    assert saved_state["retry_available"] is True
    assert saved_state["transcript_text"] is None

    # 2. Enabled, but wisprflow-sdk not installed -> 503, retains recording
    with (
        patch.object(WisprFlowService().settings, "enable_wispr_flow_sdk", True),
        patch.object(WisprFlowService, "_import_wispr_client_cls", side_effect=ImportError("No module named 'wisprflow_sdk'")),
    ):
        resp_missing = client.post(f"/api/transcribe/{asset_id}")
        assert resp_missing.status_code == 503
        assert "not installed" in resp_missing.json()["detail"].lower()

    # 3. Enabled & installed, but desktop session unauthenticated -> 503, no token leak
    mock_client = MagicMock()
    mock_client.auth_status.return_value = {"ok": False, "status": "expired", "secret_token": "should_not_leak"}
    with (
        patch.object(WisprFlowService().settings, "enable_wispr_flow_sdk", True),
        patch.object(WisprFlowService, "_import_wispr_client_cls", return_value=lambda: mock_client),
    ):
        resp_unauth = client.post(f"/api/transcribe/{asset_id}")
        assert resp_unauth.status_code == 503
        assert "should_not_leak" not in resp_unauth.text
        assert "not authenticated" in resp_unauth.json()["detail"].lower()

    _cleanup_transcription(asset_id)


def test_uploaded_audio_wispr_sdk_success_and_recipe_conversion():
    asset_id = "asset_wispr_ok_01"
    _register_test_audio(asset_id)
    _cleanup_transcription(asset_id)

    mock_client = MagicMock()
    mock_client.auth_status.return_value = {"ok": True, "status": "valid"}
    mock_client.transcribe.return_value = SimpleNamespace(
        final=(
            "Kadhai vich andaze naal thoda jeha desi ghee garam karo. "
            "Carrots nu changi tarah bhun lo jadon tak rang badal na jaave. "
            "Zarurat anusaar cheeni te ik mutthi bhar badam pa deo."
        ),
        raw="kadhai vich andaze naal thoda jeha desi ghee garam karo",
        formatted=None,
    )

    with (
        patch.object(WisprFlowService().settings, "enable_wispr_flow_sdk", True),
        patch.object(WisprFlowService, "_import_wispr_client_cls", return_value=lambda: mock_client),
    ):
        tr_resp = client.post(f"/api/transcribe/{asset_id}?language=Punjabi")
        assert tr_resp.status_code == 200
        tr = tr_resp.json()
        assert tr["status"] == "COMPLETED"
        assert "andaze naal" in tr["transcript_text"]
        assert len(tr["segments"]) == 3
        assert tr["segments"][0]["timestamp"] == ""  # Never invents fake timestamps

        # Convert transcript to structured recipe
        rec_resp = client.post(
            "/api/recipes/from-transcript",
            json={
                "recipe_name": "Nani's Dictated Gajar Halwa",
                "language": "Punjabi",
                "transcript_text": tr["transcript_text"],
                "source_type": "wispr_sdk_audio",
                "asset_id": asset_id,
                "family_tips": "Stir continuously on low flame.",
            },
        )
        assert rec_resp.status_code == 201
        recipe = rec_resp.json()
        assert recipe["is_demo"] is False
        assert recipe["analysis_source"] == "wispr_flow_sdk_audio"
        assert recipe["story_note"] == "Stir continuously on low flame."
        assert len(recipe["media_assets"]) == 1
        assert recipe["media_assets"][0]["asset_id"] == asset_id

        # Check Dadi's Secret preservation and no invented quantities
        wisdom = recipe["traditional_wisdom"]
        assert len(wisdom) == 3
        assert any("andaze naal" in w["original_expression"].lower() for w in wisdom)
        assert any("zarurat anusaar" in w["original_expression"].lower() for w in wisdom)
        for ing in recipe["ingredients"]:
            assert ing["estimated_quantity"] == "Needs confirmation"
            assert ing["needs_confirmation"] is True

        assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204

    _cleanup_transcription(asset_id)


def test_live_voice_dictation_preserves_punjabi_hindi_unicode_and_expressions():
    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Dadi's Mixed Punjabi Hindi Kheer",
            "language": "Punjabi",
            "transcript_text": (
                "ਪਤੀਲੇ ਵਿੱਚ ਅੰਦਾਜ਼ੇ ਨਾਲ ਥੋੜ੍ਹਾ ਜਿਹਾ ਦੁੱਧ ਗਰਮ ਕਰੋ।\n"
                "ज़रूरत अनुसार चीनी और एक मुट्ठी भर बादाम डाल दो।"
            ),
            "source_type": "live_dictation",
            "family_tips": "Keep stirring from the bottom so milk does not scorch.",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()
    assert recipe["is_demo"] is False
    assert recipe["analysis_source"] == "wispr_flow_live_dictation"
    assert len(recipe["steps"]) == 2
    assert "ਅੰਦਾਜ਼ੇ ਨਾਲ" in recipe["steps"][0]["original_phrase"]
    assert "ज़रूरत अनुसार" in recipe["steps"][1]["original_phrase"]
    assert len(recipe["traditional_wisdom"]) == 2
    assert recipe["traditional_wisdom"][0]["quantity_certainty"] == "Unknown"
    assert recipe["traditional_wisdom"][1]["quantity_certainty"] == "Estimated"

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204
