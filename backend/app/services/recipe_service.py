"""
Recipe Persistence Service for Andaaz Se.

In AWS mode: stores recipes in Amazon DynamoDB (`andaaz_se_recipes`).
In Local mode: persists recipes in `storage/db/recipes.json` and pre-seeds
the clearly labeled Hackathon Demonstration recipe ("Dadi's Gajar Ka Halwa").
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.agents.recipe_agent import _synthesize_deterministic_recipe
from app.config import check_aws_credentials_available, get_settings
from app.models.recipe import IngredientItem, RecipeDocument, RecipeStep, RecipeUpdateRequest, utc_now_iso
from app.services.wispr_service import build_demo_gajar_halwa_transcript
from app.utils.logger import get_logger
from app.utils.validators import validate_recipe_json

logger = get_logger(__name__)


def _to_dynamo_safe(obj: Any) -> Any:
    """Convert floats recursively to Decimal for DynamoDB compatibility."""
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_dynamo_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_dynamo_safe(v) for v in obj]
    return obj


def _from_dynamo_safe(obj: Any) -> Any:
    """Convert DynamoDB Decimals back into standard Python ints/floats."""
    if isinstance(obj, Decimal):
        return int(obj) if obj % 1 == 0 else float(obj)
    if isinstance(obj, dict):
        return {k: _from_dynamo_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_from_dynamo_safe(v) for v in obj]
    return obj


def build_hackathon_demo_recipe() -> RecipeDocument:
    """
    Build the seeded Hackathon Demonstration recipe:
    "Dadi's Traditional Punjabi Gajar Ka Halwa" with exact four-step sequence,
    unspecified unconfirmed ingredient quantities, and no invented steps or tips.
    """
    ingredients = [
        IngredientItem(
            id="demo_ing_carrots",
            name="Carrots",
            regional_name="Gajar / Gajrela",
            category="Vegetable",
            confidence="high",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Fresh winter red carrots.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id="demo_ing_milk",
            name="Milk",
            regional_name="Dudh / Doodh",
            category="Dairy",
            confidence="high",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Whole milk used for cooking the carrots.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id="demo_ing_sugar",
            name="Sugar",
            regional_name="Cheeni / Shakkar",
            category="Sweetener",
            confidence="medium",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sweetener added once the milk reduces.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id="demo_ing_ghee",
            name="Desi Ghee",
            regional_name="Desi Ghee",
            category="Cooking fat",
            confidence="medium",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Clarified butter added during final roasting.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
    ]

    transcript = build_demo_gajar_halwa_transcript("Punjabi")

    doc = _synthesize_deterministic_recipe(
        recipe_id="demo_dadi_gajar_ka_halwa",
        recipe_name="Dadi's Traditional Punjabi Gajar Ka Halwa",
        language="Punjabi",
        cuisine="Punjabi",
        category="Traditional Dessert",
        description=(
            "Traditional winter carrot halwa cooked slowly with milk and finished "
            "by roasting thoroughly with desi ghee."
        ),
        ingredients=ingredients,
        transcript=transcript,
        frames=[],
        mode="local",
        is_demo=True,
        analysis_source="hackathon_demo_sample",
        video_filename="dadi_gajar_ka_halwa_sample.mp4",
        video_url=None,
    )
    doc.steps = [
        RecipeStep(
            step_number=1,
            cooking_stage="Prepare the Carrots",
            ingredient_used="Carrots",
            ingredients_used=["Carrots"],
            instruction="Wash, peel and grate the carrots.",
            original_phrase=transcript[0].original_phrase,
            visual_cue="",
            visual_source="none",
            visual_reference_url=None,
            cooking_tip="",
            unverified_notes=["Carrots: quantity requires confirmation."],
            approximate_duration=None,
            duration_supported_by_recording=False,
            timestamp=transcript[0].timestamp,
            needs_confirmation=True,
        ),
        RecipeStep(
            step_number=2,
            cooking_stage="Cook with Milk",
            ingredient_used="Carrots, Milk",
            ingredients_used=["Carrots", "Milk"],
            instruction="Add grated carrots and milk to a kadai and cook.",
            original_phrase=transcript[1].original_phrase,
            visual_cue="",
            visual_source="none",
            visual_reference_url=None,
            cooking_tip="",
            unverified_notes=[
                "Carrots: quantity requires confirmation.",
                "Milk: quantity requires confirmation.",
            ],
            approximate_duration=None,
            duration_supported_by_recording=False,
            timestamp=transcript[1].timestamp,
            needs_confirmation=True,
        ),
        RecipeStep(
            step_number=3,
            cooking_stage="Add Sugar",
            ingredient_used="Sugar",
            ingredients_used=["Sugar"],
            instruction="When the milk has reduced, add a little sugar.",
            original_phrase=transcript[2].original_phrase,
            visual_cue="",
            visual_source="none",
            visual_reference_url=None,
            cooking_tip="",
            unverified_notes=["Sugar: quantity requires confirmation."],
            approximate_duration=None,
            duration_supported_by_recording=False,
            timestamp=transcript[2].timestamp,
            needs_confirmation=True,
        ),
        RecipeStep(
            step_number=4,
            cooking_stage="Roast the Halwa",
            ingredient_used="Desi Ghee",
            ingredients_used=["Desi Ghee"],
            instruction="Add desi ghee and roast thoroughly until the colour changes.",
            original_phrase=transcript[3].original_phrase,
            visual_cue="",
            visual_source="none",
            visual_reference_url=None,
            cooking_tip="",
            unverified_notes=["Desi Ghee: quantity requires confirmation."],
            approximate_duration=None,
            duration_supported_by_recording=False,
            timestamp=transcript[3].timestamp,
            needs_confirmation=True,
        ),
    ]
    doc.story_note = (
        "Sample seeded recipe demonstrating Dadi's Traditional Punjabi Gajar Ka Halwa "
        "in four spoken steps without invented measurements or extra stages."
    )
    return doc


class RecipeService:
    """CRUD repository for Family Recipe Library (DynamoDB or local JSON)."""

    def __init__(self) -> None:
        self.settings = get_settings()
        if not self.settings.is_aws_mode:
            self._ensure_seeded_local()

    def _use_aws(self) -> bool:
        return self.settings.is_dynamodb_enabled and check_aws_credentials_available().get("available", False)

    def _allow_local_fallback(self) -> bool:
        # Never silently save/read production data to ephemeral local container storage in AWS mode
        return not self.settings.is_aws_mode

    def _dynamo_table(self):
        import boto3

        ddb = boto3.resource("dynamodb", region_name=self.settings.aws_region)
        return ddb.Table(self.settings.dynamodb_recipes_table)

    def _scan_all_dynamo(self) -> List[Dict[str, Any]]:
        table = self._dynamo_table()
        items: List[Dict[str, Any]] = []
        resp = table.scan()
        items.extend(resp.get("Items", []))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(resp.get("Items", []))
        return [_from_dynamo_safe(item) for item in items]

    def _local_db_path(self) -> Path:
        return self.settings.storage_path / "db" / "recipes.json"

    def _ensure_seeded_local(self) -> None:
        if self.settings.is_aws_mode:
            return
        path = self._local_db_path()
        if not path.exists():
            demo = build_hackathon_demo_recipe()
            path.write_text(
                json.dumps([demo.model_dump()], indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            return
        try:
            rows = json.loads(path.read_text(encoding="utf-8"))
            updated = False
            for idx, row in enumerate(rows):
                if row.get("recipe_id") == "demo_dadi_gajar_ka_halwa":
                    steps = row.get("steps") or []
                    expected_stages = [
                        "Prepare the Carrots",
                        "Cook with Milk",
                        "Add Sugar",
                        "Roast the Halwa",
                    ]
                    actual_stages = [s.get("cooking_stage") for s in steps]
                    if actual_stages != expected_stages or len(steps) != 4:
                        rows[idx] = build_hackathon_demo_recipe().model_dump()
                        updated = True
                    break
            if updated:
                path.write_text(
                    json.dumps(rows, indent=2, ensure_ascii=False),
                    encoding="utf-8",
                )
        except Exception:
            pass

    def _read_local(self) -> List[Dict[str, Any]]:
        self._ensure_seeded_local()
        try:
            return json.loads(self._local_db_path().read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_local(self, rows: List[Dict[str, Any]]) -> None:
        self._local_db_path().write_text(
            json.dumps(rows, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def save_recipe(self, recipe: RecipeDocument) -> RecipeDocument:
        """Validate and persist a recipe to DynamoDB (AWS mode) or local JSON store."""
        recipe.updated_at = utc_now_iso()
        validated = validate_recipe_json(recipe.model_dump())

        if self._use_aws():
            try:
                self._dynamo_table().put_item(Item=_to_dynamo_safe(validated.model_dump()))
                logger.info(f"Saved recipe {validated.recipe_id} to DynamoDB.")
                return validated
            except Exception as exc:
                if not self._allow_local_fallback():
                    logger.error(f"DynamoDB save_recipe failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to save recipe to Amazon DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB save_recipe failed, saving locally as fallback: {exc}")
        elif self.settings.is_aws_mode:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Amazon DynamoDB persistence is required in AWS mode (check credentials and ENABLE_DYNAMODB).",
            )

        rows = self._read_local()
        rows = [r for r in rows if r.get("recipe_id") != validated.recipe_id]
        rows.insert(0, validated.model_dump())
        self._write_local(rows)
        return validated

    def _refresh_media_urls(self, doc: RecipeDocument) -> RecipeDocument:
        """Refresh S3 presigned URLs cleanly when private S3 is active so saved frames/videos never expire."""
        try:
            from app.services.s3_service import StorageService

            storage = StorageService()
            if not storage._use_s3():
                return doc

            url_by_old: Dict[str, str] = {}
            for asset in doc.media_assets:
                if asset.s3_key:
                    new_url = storage.create_presigned_get_url(asset.s3_key)
                    if asset.media_url:
                        url_by_old[asset.media_url] = new_url
                    asset.media_url = new_url
                    if asset.media_type == "video":
                        doc.video_url = new_url

            for obs in doc.cooking_timeline:
                if obs.s3_key:
                    new_url = storage.create_presigned_get_url(obs.s3_key)
                    if obs.image_url:
                        url_by_old[obs.image_url] = new_url
                    obs.image_url = new_url

            if doc.thumbnail_url and doc.thumbnail_url in url_by_old:
                doc.thumbnail_url = url_by_old[doc.thumbnail_url]
            elif not doc.thumbnail_url and doc.cooking_timeline:
                first_img = next((o.image_url for o in doc.cooking_timeline if o.image_url), None)
                if first_img:
                    doc.thumbnail_url = first_img

            for st in doc.steps:
                if st.visual_reference_url and st.visual_reference_url in url_by_old:
                    st.visual_reference_url = url_by_old[st.visual_reference_url]
        except Exception as exc:
            logger.warning(f"S3 presigned URL refresh skipped: {exc}")
        return doc

    def list_recipes(
        self,
        search: Optional[str] = None,
        cuisine: Optional[str] = None,
        category: Optional[str] = None,
        language: Optional[str] = None,
    ) -> List[RecipeDocument]:
        """List saved recipes with optional search and category/cuisine/language filters."""
        raw_items: List[Dict[str, Any]] = []
        if self._use_aws():
            try:
                raw_items = self._scan_all_dynamo()
            except Exception as exc:
                if not self._allow_local_fallback():
                    logger.error(f"DynamoDB list_recipes failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to list recipes from Amazon DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB list_recipes fallback to local store: {exc}")
                raw_items = self._read_local()
        elif self.settings.is_aws_mode:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Amazon DynamoDB persistence is required in AWS mode.",
            )
        else:
            raw_items = self._read_local()

        docs = [self._refresh_media_urls(RecipeDocument.model_validate(item)) for item in raw_items]
        docs.sort(key=lambda r: r.updated_at, reverse=True)

        if search:
            q = search.strip().lower()
            docs = [
                d
                for d in docs
                if q in d.recipe_name.lower()
                or q in d.description.lower()
                or q in d.cuisine.lower()
                or q in d.category.lower()
                or q in d.story_note.lower()
                or any(
                    q in i.name.lower() or q in (i.regional_name or "").lower()
                    for i in d.ingredients
                )
                or any(
                    q in s.instruction.lower() or q in s.cooking_stage.lower()
                    for s in d.steps
                )
            ]
        if cuisine and cuisine.lower() != "all":
            docs = [d for d in docs if cuisine.lower() in d.cuisine.lower()]
        if category and category.lower() != "all":
            docs = [d for d in docs if category.lower() in d.category.lower()]
        if language and language.lower() != "all":
            docs = [d for d in docs if language.lower() == d.language.lower()]
        return docs

    def get_recipe(self, recipe_id: str) -> Optional[RecipeDocument]:
        if self._use_aws():
            try:
                resp = self._dynamo_table().get_item(Key={"recipe_id": recipe_id})
                item = resp.get("Item")
                if item:
                    return self._refresh_media_urls(RecipeDocument.model_validate(_from_dynamo_safe(item)))
                if not self._allow_local_fallback():
                    return None
            except Exception as exc:
                if not self._allow_local_fallback():
                    logger.error(f"DynamoDB get_recipe failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to retrieve recipe from Amazon DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB get_recipe fallback: {exc}")
        elif self.settings.is_aws_mode:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Amazon DynamoDB persistence is required in AWS mode.",
            )

        for item in self._read_local():
            if item.get("recipe_id") == recipe_id:
                return self._refresh_media_urls(RecipeDocument.model_validate(item))
        return None

    def update_recipe(self, recipe_id: str, patch: RecipeUpdateRequest) -> Optional[RecipeDocument]:
        existing = self.get_recipe(recipe_id)
        if not existing:
            return None

        update_data = patch.model_dump(exclude_unset=True)
        merged = existing.model_dump()
        merged.update(update_data)
        merged["updated_at"] = utc_now_iso()
        updated = validate_recipe_json(merged)
        return self.save_recipe(updated)

    def delete_recipe(self, recipe_id: str) -> bool:
        if self._use_aws():
            try:
                resp = self._dynamo_table().delete_item(
                    Key={"recipe_id": recipe_id},
                    ReturnValues="ALL_OLD",
                )
                return bool(resp.get("Attributes"))
            except Exception as exc:
                if not self._allow_local_fallback():
                    logger.error(f"DynamoDB delete_recipe failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to delete recipe from Amazon DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB delete_recipe fallback: {exc}")
        elif self.settings.is_aws_mode:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Amazon DynamoDB persistence is required in AWS mode.",
            )

        rows = self._read_local()
        filtered = [r for r in rows if r.get("recipe_id") != recipe_id]
        if len(filtered) == len(rows):
            return False
        self._write_local(filtered)
        return True

    def check_dynamodb_health(self) -> Dict[str, Any]:
        """Verify Amazon DynamoDB table connectivity when enabled."""
        table_name = self.settings.dynamodb_recipes_table
        region = self.settings.aws_region
        if not self.settings.is_dynamodb_enabled:
            return {
                "status": "local_json_store",
                "configured": False,
                "table": table_name,
                "region": region,
            }
        creds = check_aws_credentials_available()
        if not creds.get("available"):
            return {
                "status": "error" if self.settings.is_aws_mode else "local_fallback_no_credentials",
                "configured": True,
                "table": table_name,
                "region": region,
                "credentials_available": False,
                "detail": creds.get("reason") or "AWS credentials unavailable.",
            }
        try:
            import boto3

            client = boto3.client("dynamodb", region_name=region)
            desc = client.describe_table(TableName=table_name).get("Table", {})
            return {
                "status": "connected",
                "configured": True,
                "table": table_name,
                "table_status": desc.get("TableStatus", "ACTIVE"),
                "item_count": desc.get("ItemCount", 0),
                "region": region,
                "credentials_available": True,
            }
        except Exception as exc:
            return {
                "status": "error",
                "configured": True,
                "table": table_name,
                "region": region,
                "credentials_available": True,
                "error": str(exc),
            }

    def reset_demo_recipe(self) -> RecipeDocument:
        demo = build_hackathon_demo_recipe()
        return self.save_recipe(demo)

    def generate_new_recipe_id(self) -> str:
        return f"recipe_{uuid.uuid4().hex[:10]}"
