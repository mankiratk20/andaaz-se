"""
Ingredient Recognition & Confirmation Service for Andaaz Se.

Supports:
- Analyzing uploaded ingredient photos via Amazon Bedrock (or local sample fallback)
- Extracting a representative frame from an uploaded cooking video for ingredient detection
- Persisting and updating user-confirmed ingredient lists (edit, add, remove, confirm)
"""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.config import check_aws_credentials_available, get_settings
from app.models.recipe import (
    IngredientAnalysisResponse,
    IngredientItem,
    utc_now_iso,
)
from app.services.bedrock_service import BedrockService
from app.services.recipe_service import _from_dynamo_safe, _to_dynamo_safe
from app.services.s3_service import StorageService
from app.services.video_service import VideoService
from app.utils.logger import get_logger

logger = get_logger(__name__)


class IngredientService:
    """Manages AI ingredient detection and user confirmation persistence."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.bedrock = BedrockService()
        self.storage = StorageService()
        self.video_service = VideoService()

    def _local_store_file(self) -> Path:
        return self.settings.storage_path / "db" / "ingredient_analyses.json"

    def _use_aws(self) -> bool:
        return self.settings.is_dynamodb_enabled and check_aws_credentials_available().get("available", False)

    def _dynamo_table(self):
        import boto3

        ddb = boto3.resource("dynamodb", region_name=self.settings.aws_region)
        return ddb.Table(self.settings.dynamodb_ingredients_table)

    def _read_local_all(self) -> List[Dict[str, Any]]:
        path = self._local_store_file()
        if not path.exists():
            return []
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return []

    def _write_local_all(self, rows: List[Dict[str, Any]]) -> None:
        path = self._local_store_file()
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    def _save_analysis(self, doc: IngredientAnalysisResponse) -> None:
        payload = doc.model_dump()
        if self._use_aws():
            try:
                self._dynamo_table().put_item(Item=_to_dynamo_safe(payload))
                return
            except Exception as exc:
                logger.error(f"DynamoDB ingredient analysis save failed: {exc}")
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Failed to persist ingredient list to DynamoDB: {exc}",
                ) from exc

        try:
            rows = self._read_local_all()
            rows = [r for r in rows if r.get("analysis_id") != doc.analysis_id]
            rows.insert(0, payload)
            self._write_local_all(rows[:50])
        except Exception as exc:
            logger.error(f"Local ingredient analysis save failed: {exc}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to persist ingredient list locally: {exc}",
            ) from exc

    def list_analyses(self) -> List[IngredientAnalysisResponse]:
        if self._use_aws():
            try:
                table = self._dynamo_table()
                raw_items: List[Dict[str, Any]] = []
                resp = table.scan()
                raw_items.extend(resp.get("Items", []))
                while "LastEvaluatedKey" in resp:
                    resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
                    raw_items.extend(resp.get("Items", []))
                items = [_from_dynamo_safe(item) for item in raw_items]
                items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
                return [IngredientAnalysisResponse.model_validate(i) for i in items[:50]]
            except Exception as exc:
                if self.settings.is_aws_mode:
                    logger.error(f"DynamoDB ingredient scan failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to list ingredient analyses from DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB ingredient scan fallback: {exc}")
        elif self.settings.is_aws_mode:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Amazon DynamoDB is required in AWS mode.",
            )

        rows = self._read_local_all()
        return [IngredientAnalysisResponse.model_validate(r) for r in rows]

    def get_analysis(self, analysis_id: str) -> Optional[IngredientAnalysisResponse]:
        if self._use_aws():
            try:
                resp = self._dynamo_table().get_item(Key={"analysis_id": analysis_id})
                item = resp.get("Item")
                if item:
                    return IngredientAnalysisResponse.model_validate(_from_dynamo_safe(item))
                if self.settings.is_aws_mode:
                    return None
            except Exception as exc:
                if self.settings.is_aws_mode:
                    logger.error(f"DynamoDB get_analysis failed in AWS mode: {exc}")
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Failed to fetch ingredient analysis from DynamoDB: {exc}",
                    ) from exc
                logger.warning(f"DynamoDB get_analysis fallback: {exc}")

        for item in self._read_local_all():
            if item.get("analysis_id") == analysis_id:
                return IngredientAnalysisResponse.model_validate(item)
        return None

    def analyze_image(
        self,
        image_bytes: bytes,
        filename: str,
        content_type: Optional[str],
        preview_url: Optional[str] = None,
        context_hint: str = "",
        source_type: str = "image",
        allow_sample_fallback: bool = False,
    ) -> IngredientAnalysisResponse:
        """Analyze an image and persist the initial AI detections."""
        result = self.bedrock.analyze_ingredients_image(
            image_bytes=image_bytes,
            filename=filename,
            content_type=content_type,
            context_hint=context_hint,
            allow_sample_fallback=allow_sample_fallback,
        )
        doc = IngredientAnalysisResponse(
            analysis_id=f"ing_analysis_{uuid.uuid4().hex[:8]}",
            source_type=source_type,  # type: ignore[arg-type]
            preview_url=preview_url,
            mode="aws" if self._use_aws() else "local",
            is_demo=bool(result.get("is_demo", True)),
            analysis_source=result.get("analysis_source", "local_sample_fallback"),
            model_used=result.get("model_used"),
            ingredients=result.get("ingredients", []),
            notes=result.get("notes", []),
            created_at=utc_now_iso(),
        )
        self._save_analysis(doc)
        return doc

    def analyze_video_for_ingredients(
        self,
        video_path: Path,
        context_hint: str = "",
    ) -> IngredientAnalysisResponse:
        """Extract a keyframe from an uploaded video and run multimodal ingredient analysis."""
        temp_id = f"ingvid_{uuid.uuid4().hex[:8]}"
        frames = self.video_service.extract_frames(video_path=video_path, job_id=temp_id, num_frames=1)
        if frames:
            frame = frames[0]
            frame_bytes = Path(frame["local_path"]).read_bytes()
            return self.analyze_image(
                image_bytes=frame_bytes,
                filename=frame["filename"],
                content_type="image/jpeg",
                preview_url=frame.get("image_url"),
                context_hint=context_hint or "Extracted keyframe from uploaded cooking video.",
                source_type="video_frame",
            )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Could not extract a readable video frame for ingredient recognition. Try uploading a clear photo or enter ingredients manually.",
        )

    @staticmethod
    def _normalize_confirmed_items(ingredients: List[IngredientItem]) -> List[IngredientItem]:
        cleaned: List[IngredientItem] = []
        for item in ingredients:
            if not item.id:
                item.id = f"ing_{uuid.uuid4().hex[:6]}"
            qty = (item.estimated_quantity or "").strip()
            has_real_qty = bool(qty) and qty.lower() != "needs confirmation"
            if not has_real_qty:
                item.estimated_quantity = "Needs confirmation"
                item.needs_confirmation = True
                if item.quantity_source == "user_confirmed":
                    item.quantity_source = "needs_confirmation"
            else:
                if item.confirmed:
                    item.needs_confirmation = False
                    item.uncertain_label = None
                    item.quantity_source = "user_confirmed"
            if item.confirmed and item.uncertain_label == "Uncertain — please confirm":
                item.uncertain_label = None
            cleaned.append(item)
        return cleaned

    def create_manual_list(
        self,
        ingredients: List[IngredientItem],
        notes: Optional[List[str]] = None,
    ) -> IngredientAnalysisResponse:
        """Persist a manually entered or confirmed ingredient list."""
        cleaned = self._normalize_confirmed_items(ingredients)
        doc = IngredientAnalysisResponse(
            analysis_id=f"ing_manual_{uuid.uuid4().hex[:8]}",
            source_type="sample",
            preview_url=None,
            mode="aws" if self._use_aws() else "local",
            is_demo=False,
            analysis_source="user_manual_entry",
            model_used=None,
            ingredients=cleaned,
            notes=notes or ["Manually entered and saved by family cook."],
            created_at=utc_now_iso(),
        )
        self._save_analysis(doc)
        return doc

    def confirm_ingredients(
        self,
        analysis_id: str,
        ingredients: List[IngredientItem],
        notes: Optional[List[str]] = None,
    ) -> Optional[IngredientAnalysisResponse]:
        """Update an ingredient analysis with user-confirmed, edited, or added ingredients."""
        existing = self.get_analysis(analysis_id)
        if not existing:
            return None

        existing.ingredients = self._normalize_confirmed_items(ingredients)
        if notes is not None:
            existing.notes = notes
        self._save_analysis(existing)
        return existing
