"""
Image validation and sample Gajar Ka Halwa helper service for Andaaz Se.

Amazon Bedrock is disabled in this project:
- Real uploaded images and videos never invoke Bedrock or substitute demo Gajar Ka Halwa data.
- Sample data helpers are strictly isolated to explicit demo requests (`allow_sample_fallback=True`
  or `use_demo_scenario=True`).
"""

from __future__ import annotations

import io
import json
import re
import uuid
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from PIL import Image, UnidentifiedImageError

from app.config import check_aws_credentials_available, get_settings
from app.models.recipe import (
    CookingFrameObservation,
    IngredientItem,
    TranscriptSegment,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _extract_json_block(raw_text: str) -> Any:
    """Extract JSON array or object from a model text response."""
    cleaned = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    return json.loads(cleaned)


def sample_gajar_halwa_ingredients() -> List[IngredientItem]:
    """
    Sample fallback ingredient detections for the Gajar Ka Halwa demonstration.
    Strictly follows Andaaz Se uncertainty rules: never invents exact weights or confidence scores.
    """
    return [
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Carrots",
            regional_name="Gajar / Gajrela",
            category="Vegetable",
            confidence="high",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: fresh bright red-orange seasonal winter carrots, whole or freshly grated.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Milk",
            regional_name="Dudh / Doodh",
            category="Dairy",
            confidence="high",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: full-cream white dairy milk visible in a steel bowl or being poured.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Ghee",
            regional_name="Desi Ghee",
            category="Cooking fat",
            confidence="medium",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: golden clarified butter melting in a heavy-bottomed kadhai.",
            form="cooked",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Sugar",
            regional_name="Cheeni / Shakkar",
            category="Sweetener",
            confidence="medium",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: granulated white crystals in a small katori; exact sweetness needs cook confirmation.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Almonds",
            regional_name="Badam",
            category="Dry fruit",
            confidence="high",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: whole or slivered brown-skinned almonds kept ready for garnishing.",
            form="raw",
            needs_confirmation=True,
            uncertain_label=None,
            confirmed=False,
        ),
        IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name="Green Cardamom (Uncertain — please confirm)",
            regional_name="Chhoti Elaichi",
            category="Spice / Aromatic",
            confidence="low",
            confidence_score=None,
            estimated_quantity="Needs confirmation",
            unit=None,
            quantity_source="needs_confirmation",
            visual_description="Sample demo item: small greenish-brown specks near the garnish plate; could be cardamom seeds or pistachio.",
            form="uncertain",
            needs_confirmation=True,
            uncertain_label="Uncertain — please confirm",
            confirmed=False,
        ),
    ]


def sample_gajar_halwa_frames(frames: Optional[List[Dict[str, Any]]] = None) -> List[CookingFrameObservation]:
    """
    Build sample visual cooking-stage observations aligned cleanly to the four core stages
    when running the demonstration scenario, attaching real extracted frame URLs if present.
    """
    template_stages = [
        ("00:12", 12.0, "Fresh carrots being washed, peeled and grated.", "Prepare the Carrots", "seg_1", False, "high"),
        ("00:45", 45.0, "Grated carrots and milk cooking together in a kadai.", "Cook with Milk", "seg_2", False, "medium"),
        ("01:35", 95.0, "Sugar being added after the milk has reduced.", "Add Sugar", "seg_3", False, "medium"),
        ("02:15", 135.0, "Desi ghee added and mixture roasted until the colour deepens.", "Roast the Halwa", "seg_4", False, "medium"),
    ]

    observations: List[CookingFrameObservation] = []
    for idx, (ts, sec, obs, stage, seg_id, uncertain, conf) in enumerate(template_stages):
        real_frame = frames[idx] if frames and idx < len(frames) else None
        observations.append(
            CookingFrameObservation(
                frame_index=idx,
                timestamp=real_frame["timestamp"] if real_frame else ts,
                seconds=real_frame["seconds"] if real_frame else sec,
                image_url=real_frame.get("image_url") if real_frame else None,
                s3_key=real_frame.get("s3_key") if real_frame else None,
                visual_observation=obs,
                cooking_stage=stage,
                matched_transcript_id=seg_id,
                uncertainty_flag=uncertain,
                uncertainty_note="Slight steam haze around pan rim; confirm exact doneness visually." if uncertain else None,
                confidence=conf,
            )
        )
    return observations


class BedrockService:
    """Invokes Amazon Bedrock multimodal models with honest local fallback."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _use_aws(self) -> bool:
        return False

    def _bedrock_runtime(self):
        import boto3

        return boto3.client("bedrock-runtime", region_name=self.settings.aws_region)

    @staticmethod
    def _parse_ingredient_row(raw: Dict[str, Any]) -> IngredientItem:
        conf = raw.get("confidence", "medium")
        if conf not in ("high", "medium", "low", "uncertain"):
            conf = "uncertain"
        needs_conf = bool(raw.get("needs_confirmation", True))
        uncertain_lbl = raw.get("uncertain_label")
        if conf in ("low", "uncertain"):
            needs_conf = True
            uncertain_lbl = uncertain_lbl or "Uncertain — please confirm"

        est_qty = raw.get("estimated_quantity") or "Needs confirmation"
        q_source = raw.get("quantity_source", "needs_confirmation")
        if str(est_qty).strip().lower() == "needs confirmation":
            q_source = "needs_confirmation"
            needs_conf = True
        elif q_source not in ("visual_observation", "needs_confirmation"):
            q_source = "visual_observation"

        raw_score = raw.get("confidence_score")
        parsed_score: Optional[float] = None
        if isinstance(raw_score, (int, float)) and 0.0 <= float(raw_score) <= 1.0:
            parsed_score = round(float(raw_score), 3)

        return IngredientItem(
            id=f"ing_{uuid.uuid4().hex[:6]}",
            name=raw.get("name", "Unknown ingredient"),
            regional_name=raw.get("regional_name"),
            category=raw.get("category", "General"),
            confidence=conf,
            confidence_score=parsed_score,
            estimated_quantity=est_qty,
            unit=raw.get("unit"),
            quantity_source=q_source,
            visual_description=raw.get("visual_description", ""),
            form=raw.get("form", "uncertain")
            if raw.get("form") in ("raw", "cooked", "uncertain")
            else "uncertain",
            needs_confirmation=needs_conf,
            uncertain_label=uncertain_lbl,
            confirmed=False,
        )

    @staticmethod
    def _raise_bedrock_http_error(exc: Exception) -> None:
        from botocore.exceptions import BotoCoreError, ClientError

        if isinstance(exc, ClientError):
            err_code = exc.response.get("Error", {}).get("Code", "ClientError")
            err_msg = exc.response.get("Error", {}).get("Message", str(exc))
            logger.error(f"Bedrock ClientError ({err_code}): {err_msg}")
            if err_code in ("AccessDeniedException", "UnrecognizedClientException"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Amazon Bedrock access denied ({err_code}): verify IAM policy allows "
                        "bedrock:InvokeModel in your configured region, or dictate/enter cooking instructions manually."
                    ),
                ) from exc
            if err_code == "ValidationException":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Amazon Bedrock rejected the image/video frame or model request: {err_msg}",
                ) from exc
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Amazon Bedrock request failed ({err_code}): {err_msg}",
            ) from exc
        if isinstance(exc, BotoCoreError):
            logger.error(f"Bedrock BotoCoreError: {exc}")
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Unable to reach Amazon Bedrock: {exc}",
            ) from exc
        raise exc

    @staticmethod
    def _detect_image_format(filename: str, content_type: Optional[str] = None) -> str:
        lower = (filename or "").lower()
        ctype = (content_type or "").lower()
        if lower.endswith(".png") or "png" in ctype:
            return "png"
        if lower.endswith(".webp") or "webp" in ctype:
            return "webp"
        return "jpeg"

    @staticmethod
    def _validate_image_bytes(image_bytes: bytes) -> str:
        """Verify image bytes are readable and return Bedrock-compatible format ('jpeg'|'png'|'webp')."""
        if not image_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded image is empty.",
            )
        try:
            with Image.open(io.BytesIO(image_bytes)) as img:
                img.verify()
                fmt = (img.format or "JPEG").lower()
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is not a valid readable image (JPEG, PNG, or WEBP).",
            ) from exc

        if fmt in ("jpg", "jpeg"):
            return "jpeg"
        if fmt == "png":
            return "png"
        if fmt == "webp":
            return "webp"
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported image format '{fmt}'. Please upload JPEG, PNG, or WEBP.",
        )

    def analyze_ingredients_image(
        self,
        image_bytes: bytes,
        filename: str,
        content_type: Optional[str] = None,
        context_hint: str = "",
        allow_sample_fallback: bool = False,
    ) -> Dict[str, Any]:
        """
        Analyze an ingredient or cooking image using Amazon Bedrock Multimodal Converse API.
        Never invents exact weights/volumes from an ordinary photo.
        """
        if image_bytes:
            img_format = self._validate_image_bytes(image_bytes)
        else:
            img_format = self._detect_image_format(filename, content_type)

        if allow_sample_fallback:
            items = sample_gajar_halwa_ingredients()
            return {
                "is_demo": True,
                "analysis_source": "local_sample_fallback",
                "model_used": None,
                "ingredients": items,
                "notes": [
                    "LOCAL SAMPLE MODE: Showing prepared demonstration ingredients (Carrots, Milk, Ghee, Sugar, Almonds, Cardamom) — not live image recognition.",
                    "Confidence percentages are marked 'Not available' in sample mode to avoid fake scores.",
                ],
            }

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Automatic AI visual ingredient detection is disabled (Amazon Bedrock is not used). "
                "Your file format was validated, and no sample ingredients were substituted — please add "
                "or confirm ingredients manually, or load the sample demonstration tray."
            ),
        )

    def analyze_cooking_frames(
        self,
        frames: List[Dict[str, Any]],
        transcript: List[TranscriptSegment],
        recipe_name: str,
        use_demo_fallback: bool = False,
    ) -> Dict[str, Any]:
        """
        Return sample Gajar Halwa observations ONLY when `use_demo_fallback=True`.
        For real uploads without a vision model, return unassigned extracted frames so users
        can inspect and manually attach relevant frames to recipe steps.
        """
        if use_demo_fallback:
            obs = sample_gajar_halwa_frames(frames=frames)
            for idx, item in enumerate(obs):
                if idx < len(transcript):
                    item.matched_transcript_id = transcript[idx].id
                    item.spoken_instruction = transcript[idx].original_phrase
            return {
                "is_demo": True,
                "analysis_source": "local_sample_fallback",
                "observations": obs,
            }

        unassigned: List[CookingFrameObservation] = []
        for idx, frame in enumerate(frames or []):
            unassigned.append(
                CookingFrameObservation(
                    frame_index=int(frame.get("frame_index", idx)),
                    timestamp=frame.get("timestamp", "00:00"),
                    seconds=float(frame.get("seconds", 0.0)),
                    image_url=frame.get("image_url"),
                    s3_key=frame.get("s3_key"),
                    visual_observation="Extracted keyframe from uploaded cooking video (link manually to a matching step).",
                    cooking_stage="Unassigned video frame",
                    matched_transcript_id=None,
                    spoken_instruction=None,
                    uncertainty_flag=False,
                    uncertainty_note=None,
                    confidence="medium",
                )
            )
        return {
            "is_demo": False,
            "analysis_source": "ffmpeg_extracted_frames_unassigned",
            "observations": unassigned,
        }

    def interpret_transcript_segments(
        self,
        segments: List[TranscriptSegment],
        language: str,
    ) -> List[TranscriptSegment]:
        return segments
