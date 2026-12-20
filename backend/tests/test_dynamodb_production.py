"""Production DynamoDB persistence, fail-closed AWS-mode guarantees, and migration tests."""

from __future__ import annotations

from typing import Any, Dict, List
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.models.recipe import RecipeUpdateRequest
from app.services.ingredient_service import IngredientService
from app.services.migration import migrate_local_to_dynamodb
from app.services.processing_service import ProcessingService
from app.services.recipe_service import RecipeService, build_hackathon_demo_recipe

client = TestClient(app)


class _InMemoryDynamoTable:
    """Minimal Boto3 DynamoDB Table stand-in keyed by a single partition key."""

    def __init__(self, key_name: str) -> None:
        self.key_name = key_name
        self.items: Dict[str, Dict[str, Any]] = {}

    def put_item(self, Item: Dict[str, Any]) -> Dict[str, Any]:
        self.items[str(Item[self.key_name])] = dict(Item)
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def get_item(self, Key: Dict[str, Any]) -> Dict[str, Any]:
        found = self.items.get(str(Key[self.key_name]))
        return {"Item": dict(found)} if found is not None else {}

    def scan(self, **kwargs: Any) -> Dict[str, Any]:
        # Simulate multi-page scan pagination when table has >1 item
        values = [dict(v) for v in self.items.values()]
        start = int(kwargs.get("ExclusiveStartKey", {}).get("offset", 0)) if "ExclusiveStartKey" in kwargs else 0
        page = values[start : start + 2]
        out: Dict[str, Any] = {"Items": page}
        if start + 2 < len(values):
            out["LastEvaluatedKey"] = {"offset": start + 2}
        return out

    def delete_item(self, Key: Dict[str, Any], ReturnValues: str = "NONE") -> Dict[str, Any]:
        removed = self.items.pop(str(Key[self.key_name]), None)
        if ReturnValues == "ALL_OLD" and removed is not None:
            return {"Attributes": dict(removed)}
        return {}


class _InMemoryDynamoResource:
    def __init__(self) -> None:
        self.tables = {
            "andaaz_se_recipes": _InMemoryDynamoTable("recipe_id"),
            "andaaz_se_processing_jobs": _InMemoryDynamoTable("job_id"),
            "andaaz_se_ingredient_analyses": _InMemoryDynamoTable("analysis_id"),
        }

    def Table(self, name: str) -> _InMemoryDynamoTable:
        return self.tables[name]


class _BrokenDynamoTable:
    def put_item(self, **kwargs: Any):
        raise RuntimeError("DynamoDB connection timed out")

    def scan(self, **kwargs: Any):
        raise RuntimeError("DynamoDB connection timed out")

    def get_item(self, **kwargs: Any):
        raise RuntimeError("DynamoDB connection timed out")

    def delete_item(self, **kwargs: Any):
        raise RuntimeError("DynamoDB connection timed out")


def test_dynamodb_recipe_crud_search_pagination_and_restart_retention():
    """Verify full DynamoDB recipe CRUD, search, scan pagination, and restart persistence."""
    ddb = _InMemoryDynamoResource()
    recipes_table = ddb.Table("andaaz_se_recipes")
    settings = get_settings()

    with (
        patch.object(settings, "app_mode", "aws"),
        patch.object(settings, "enable_dynamodb", True),
        patch(
            "app.services.recipe_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "ecs-task-role"},
        ),
        patch.object(RecipeService, "_dynamo_table", return_value=recipes_table),
    ):
        svc = RecipeService()

        # Save 3 distinct recipes so multi-page DynamoDB scan pagination is exercised
        demo = build_hackathon_demo_recipe()
        svc.save_recipe(demo)

        r2 = build_hackathon_demo_recipe()
        r2.recipe_id = "recipe_dynamo_dal"
        r2.recipe_name = "Mummy's Dal Tadka"
        r2.category = "Main Course"
        r2.ingredients[0].regional_name = "Arhar Dal"
        svc.save_recipe(r2)

        r3 = build_hackathon_demo_recipe()
        r3.recipe_id = "recipe_dynamo_poha"
        r3.recipe_name = "Nani's Kanda Poha"
        r3.category = "Breakfast"
        r3.ingredients[0].regional_name = "Kanda"
        svc.save_recipe(r3)

        # Fresh RecipeService simulates container restart / redeployment
        restarted = RecipeService()
        all_items = restarted.list_recipes()
        assert len(all_items) == 3

        # Search by regional ingredient name & category across DynamoDB results
        found_regional = restarted.list_recipes(search="Arhar")
        assert [r.recipe_id for r in found_regional] == ["recipe_dynamo_dal"]

        found_cat = restarted.list_recipes(search="Breakfast")
        assert [r.recipe_id for r in found_cat] == ["recipe_dynamo_poha"]

        # Update & persist
        updated = restarted.update_recipe(
            "recipe_dynamo_dal",
            RecipeUpdateRequest(story_note="Tempered with hing and jeera."),
        )
        assert updated is not None
        assert updated.story_note == "Tempered with hing and jeera."
        assert RecipeService().get_recipe("recipe_dynamo_dal").story_note == "Tempered with hing and jeera."

        # Delete existing vs nonexistent returns accurate booleans
        assert restarted.delete_recipe("recipe_dynamo_poha") is True
        assert restarted.delete_recipe("recipe_does_not_exist") is False
        assert restarted.get_recipe("recipe_dynamo_poha") is None


def test_aws_mode_never_silently_falls_back_to_local_storage():
    """In APP_MODE=aws, DynamoDB outages raise HTTP 502 instead of silently saving to ephemeral disk."""
    settings = get_settings()
    broken = _BrokenDynamoTable()

    with (
        patch.object(settings, "app_mode", "aws"),
        patch.object(settings, "enable_dynamodb", True),
        patch(
            "app.services.recipe_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "ecs-task-role"},
        ),
        patch(
            "app.services.ingredient_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "ecs-task-role"},
        ),
        patch.object(RecipeService, "_dynamo_table", return_value=broken),
        patch.object(IngredientService, "_dynamo_table", return_value=broken),
    ):
        resp = client.get("/api/recipes")
        assert resp.status_code == 502
        assert "DynamoDB" in resp.json()["detail"]

        ing_resp = client.get("/api/ingredients")
        assert ing_resp.status_code == 502
        assert "DynamoDB" in ing_resp.json()["detail"]


def test_processing_jobs_and_local_to_dynamodb_migration():
    """Verify job status persists in DynamoDB and local JSON migrates cleanly without data loss."""
    ddb = _InMemoryDynamoResource()
    settings = get_settings()

    # 1. Dry-run and real migration against mocked DynamoDB resource
    dry = migrate_local_to_dynamodb(dry_run=True, dynamodb_resource=ddb)
    assert dry["dry_run"] is True
    assert dry["recipes"]["source_count"] >= 1
    assert len(ddb.Table("andaaz_se_recipes").items) == 0

    real = migrate_local_to_dynamodb(dry_run=False, dynamodb_resource=ddb)
    assert real["recipes"]["migrated"] == real["recipes"]["source_count"]
    assert len(ddb.Table("andaaz_se_recipes").items) >= 1

    # 2. ProcessingService job persistence across cleared in-memory cache (container restart)
    jobs_table = ddb.Table("andaaz_se_processing_jobs")
    with (
        patch.object(settings, "app_mode", "aws"),
        patch.object(settings, "enable_dynamodb", True),
        patch(
            "app.services.processing_service.check_aws_credentials_available",
            return_value={"available": True, "region": "eu-north-1", "method": "ecs-task-role"},
        ),
        patch.object(ProcessingService, "_dynamo_jobs_table", return_value=jobs_table),
    ):
        from app.models.recipe import RecipeGenerateRequest

        ps = ProcessingService()
        job = ps.create_job(RecipeGenerateRequest(recipe_name="ECS Test", dictated_instructions="1. Chop carrots."))
        ProcessingService._jobs.clear()  # Simulate fresh container with empty RAM cache

        loaded = ProcessingService().get_job(job.job_id)
        assert loaded is not None
        assert loaded.recipe_name == "ECS Test"
        assert any(j.job_id == job.job_id for j in ProcessingService().list_jobs())


def test_spa_static_serving_and_api_route_precedence(tmp_path):
    """Verify React SPA routes return index.html while /api/* routes keep strict 404/API precedence."""
    from fastapi import FastAPI
    from app.main import configure_frontend_static_routes

    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "assets" / "app.js").write_text("console.log('andaaz');", encoding="utf-8")
    (dist / "index.html").write_text("<!doctype html><html><body>Andaaz Se SPA</body></html>", encoding="utf-8")

    spa_app = FastAPI()

    @spa_app.get("/api/ping")
    def _ping():
        return {"ok": True}

    configure_frontend_static_routes(spa_app, dist_dir=dist)
    spa_client = TestClient(spa_app)

    assert spa_client.get("/api/ping").status_code == 200
    assert spa_client.get("/api/ping").json() == {"ok": True}
    assert spa_client.get("/api/does-not-exist").status_code == 404
    assert "API endpoint not found" in spa_client.get("/api/does-not-exist").json()["detail"]

    root = spa_client.get("/")
    assert root.status_code == 200
    assert "Andaaz Se SPA" in root.text

    nested = spa_client.get("/recipes/demo_dadi_gajar_ka_halwa")
    assert nested.status_code == 200
    assert "Andaaz Se SPA" in nested.text

    asset = spa_client.get("/assets/app.js")
    assert asset.status_code == 200
    assert "andaaz" in asset.text


def test_video_with_audio_generates_recipe_automatically_via_offline_whisper(monkeypatch, tmp_path):
    """Uploading a cooking video with spoken audio auto-transcribes without needing typed instructions."""
    from PIL import Image
    from app.config import get_settings
    from app.models.recipe import TranscriptSegment
    from app.services.video_service import VideoService
    from app.services.video_transcription_service import VideoTranscriptionService

    settings = get_settings()
    video_name = "test_spoken_salad.mp4"
    video_path = settings.storage_path / "videos" / video_name
    video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")

    audio_file = tmp_path / "extracted.wav"
    audio_file.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt ")

    frame_file = tmp_path / "frame_01.jpg"
    Image.new("RGB", (64, 64), color=(110, 170, 80)).save(frame_file, format="JPEG")

    monkeypatch.setattr(
        VideoService,
        "extract_audio",
        lambda self, vp, jid: {"extracted": True, "local_path": str(audio_file), "s3_key": None, "size_bytes": 20},
    )
    monkeypatch.setattr(
        VideoService,
        "extract_frames",
        lambda self, vp, jid, num_frames=6: [
            {
                "frame_index": 0,
                "seconds": 2.0,
                "timestamp": "00:02",
                "filename": f"{jid}_frame_01.jpg",
                "local_path": str(frame_file),
                "s3_key": None,
                "image_url": f"/api/media/frames/{jid}_frame_01.jpg",
            }
        ],
    )
    monkeypatch.setattr(
        VideoTranscriptionService,
        "transcribe_video_audio",
        lambda self, ap, language_hint="Punjabi": {
            "segments": [
                TranscriptSegment(
                    id="seg_1",
                    timestamp="00:02",
                    seconds=2.0,
                    original_phrase="Wash and chop fresh tomatoes and cucumber.",
                    language="English",
                    english_translation="Wash and chop fresh tomatoes and cucumber.",
                    interpreted_instruction="Wash and chop fresh tomatoes and cucumber.",
                    confidence="high",
                ),
                TranscriptSegment(
                    id="seg_2",
                    timestamp="00:08",
                    seconds=8.0,
                    original_phrase="Add a little salt and lemon juice, then mix well.",
                    language="English",
                    english_translation="Add a little salt and lemon juice, then mix well.",
                    interpreted_instruction="Add a little salt and lemon juice, then mix well.",
                    confidence="high",
                ),
            ],
            "raw_text": "Wash and chop fresh tomatoes and cucumber. Add a little salt and lemon juice, then mix well.",
            "detected_language": "en",
            "resolved_language": "English",
            "source": "offline_whisper_audio",
        },
    )

    recipe_id = None
    try:
        gen_resp = client.post(
            "/api/recipes/generate",
            json={
                "recipe_name": "Fresh Spoken Salad",
                "language": "Punjabi",
                "video_id": "vid_spoken_salad",
                "video_filename": video_name,
                "video_url": f"/api/media/videos/{video_name}",
                "use_demo_scenario": False,
            },
        )
        assert gen_resp.status_code == 202
        job_id = gen_resp.json()["job_id"]

        import time as _time

        job = {}
        for _ in range(40):
            job = client.get(f"/api/processing/{job_id}").json()
            if job["status"] in ("completed", "failed"):
                break
            _time.sleep(0.05)

        assert job["status"] == "completed", job.get("error")
        recipe_id = job["recipe_id"]
        doc = client.get(f"/api/recipes/{recipe_id}").json()
        assert doc["is_demo"] is False
        assert doc["analysis_source"] == "offline_whisper_en"
        assert len(doc["steps"]) == 2
        ing_names = {i["name"] for i in doc["ingredients"]}
        assert "Tomato" in ing_names
        assert "Salt" in ing_names
    finally:
        if video_path.exists():
            video_path.unlink()
        if recipe_id:
            client.delete(f"/api/recipes/{recipe_id}")
