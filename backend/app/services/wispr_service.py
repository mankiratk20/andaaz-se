"""
Wispr Flow Integration Service for Andaaz Se.

Supports two distinct voice-input workflows:
1. Live Voice Dictation (Windows OS-level):
   Wispr Flow types Punjabi, Hindi, and English text directly into focused UI inputs/textareas.
   The backend parses and structures dictated cooking instructions into recipes while
   preserving original phrases and traditional measurements ("thoda jeha", "andaze naal",
   "zarurat anusaar") without inventing quantities.

2. Uploaded Audio Transcription (Optional Python adapter via `wisprflow-sdk`):
   - Uses the community-maintained, unofficial `wisprflow-sdk` (`WisprClient`) when installed
     and explicitly enabled (`ENABLE_WISPR_FLOW_SDK=true`).
   - Never automatically patches or modifies the installed Wispr Flow application.
   - Never exposes authentication tokens or session files.
   - Never generates fake transcripts: if the SDK is unavailable or authentication fails,
     returns a clear error and retains the uploaded recording for retry.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status

from app.config import (
    check_ffmpeg_available,
    check_wispr_sdk_available,
    get_settings,
)
from app.models.recipe import (
    IngredientItem,
    RecipeDocument,
    RecipeFromTranscriptRequest,
    RecipeMediaAsset,
    TranscriptSegment,
    WisprTranscriptionResponse,
    utc_now_iso,
)
from app.services.s3_service import S3Service
from app.utils.ingredient_catalog import COOKING_INGREDIENT_CATALOG
from app.utils.logger import get_logger

logger = get_logger(__name__)

WISPR_LANGUAGE_MAP = {
    "Punjabi": ["en", "hien"],
    "Hindi": ["hi", "hien"],
    "English": ["en"],
}

_DETECTABLE_INGREDIENTS = COOKING_INGREDIENT_CATALOG
_MASK_COMPOUND_ING_NAMES = {
    "Coconut Milk",
    "Tomato Puree",
    "Mustard Oil",
    "Lemon Juice",
    "Black Salt",
}


def _keyword_matches_text(keyword: str, lower_text: str) -> bool:
    """Match ASCII keywords on word boundaries so 'oil' never matches 'boil'."""
    if keyword.isascii():
        return bool(re.search(rf"\b{re.escape(keyword)}\b", lower_text))
    return keyword in lower_text


def build_demo_gajar_halwa_transcript(language: str = "Punjabi") -> List[TranscriptSegment]:
    """
    Clearly labeled sample transcript for 'Dadi making traditional Punjabi Gajar Ka Halwa'.
    Used ONLY in local/demo mode for the demonstration scenario.
    """
    if language == "Hindi":
        rows = [
            ("seg_1", "00:12", 12.0, "Gajar ko achhi tarah dho kar kaddukas kar lo.", "Wash, peel and grate the carrots.", "Wash, peel and grate the carrots."),
            ("seg_2", "00:45", 45.0, "Phir ek kadhai mein gajar aur doodh daal kar pakao.", "Add grated carrots and milk to a kadai and cook.", "Add grated carrots and milk to a kadai and cook."),
            ("seg_3", "01:35", 95.0, "Jab doodh kam ho jaaye, thodi si cheeni daal do.", "When the milk has reduced, add a little sugar.", "When the milk has reduced, add a little sugar."),
            ("seg_4", "02:15", 135.0, "Phir desi ghee daal kar achhi tarah bhun lo, jab tak rang badal na jaaye.", "Add desi ghee and roast thoroughly until the colour changes.", "Add desi ghee and roast thoroughly until the colour changes."),
        ]
    elif language == "English":
        rows = [
            ("seg_1", "00:12", 12.0, "Wash, peel and grate the fresh carrots thoroughly.", "Wash, peel and grate the carrots.", "Wash, peel and grate the carrots."),
            ("seg_2", "00:45", 45.0, "Add grated carrots and milk to a kadai and cook.", "Add grated carrots and milk to a kadai and cook.", "Add grated carrots and milk to a kadai and cook."),
            ("seg_3", "01:35", 95.0, "When the milk has reduced, add a little sugar.", "When the milk has reduced, add a little sugar.", "When the milk has reduced, add a little sugar."),
            ("seg_4", "02:15", 135.0, "Add desi ghee and roast thoroughly until the colour changes.", "Add desi ghee and roast thoroughly until the colour changes.", "Add desi ghee and roast thoroughly until the colour changes."),
        ]
    else:
        rows = [
            ("seg_1", "00:12", 12.0, "Dadi kehndi hai sab ton pehla gajar nu changi tarah kaddukas kar lo.", "Wash, peel and grate the carrots.", "Wash, peel and grate the carrots."),
            ("seg_2", "00:45", 45.0, "Phir ik kadai vich gajar te doodh pa ke pakao.", "Add grated carrots and milk to a kadai and cook.", "Add grated carrots and milk to a kadai and cook."),
            ("seg_3", "01:35", 95.0, "Jadon doodh ghatt ho jaave, thodi jehi cheeni pao.", "When the milk has reduced, add a little sugar.", "When the milk has reduced, add a little sugar."),
            ("seg_4", "02:15", 135.0, "Phir desi ghee pa ke changi tarah bhun lo, jadon tak rang badal na jaave.", "Add desi ghee and roast thoroughly until the colour changes.", "Add desi ghee and roast thoroughly until the colour changes."),
        ]

    return [
        TranscriptSegment(
            id=rid,
            timestamp=ts,
            seconds=sec,
            original_phrase=orig,
            language=language,
            english_translation=trans,
            interpreted_instruction=interp,
            confidence="medium",
            uncertainty_note="Sample local transcript — verify spoken phrases against your recording.",
            edited=False,
        )
        for rid, ts, sec, orig, trans, interp in rows
    ]


def parse_transcript_text_to_segments(
    text: str,
    language: str = "Punjabi",
) -> List[TranscriptSegment]:
    """
    Split dictated or transcribed Punjabi/Hindi/English text into ordered TranscriptSegments
    without inventing fake timestamps.
    """
    from app.agents.recipe_agent import (
        _classify_sentence_action,
        _consolidate_related_sentences,
        _resolve_sentence_translation,
    )

    raw_lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    raw_sentences: List[str] = []
    for line in raw_lines:
        # Never split list prefixes like "1. Dadi..." into standalone fake steps
        parts = re.split(r"(?<!\b\d)(?<!\b\d\d)(?<=[.!?।])\s+", line)
        for part in parts:
            cleaned = re.sub(r"^\s*\d+[\.\)]\s*", "", part.strip()).strip()
            if cleaned:
                raw_sentences.append(cleaned)

    # Merge dependent supporting clauses and group closely related multi-sentence actions
    # belonging to the same preparation stage while preserving exact chronological order.
    sentences = _consolidate_related_sentences(raw_sentences)

    segments: List[TranscriptSegment] = []
    for idx, phrase in enumerate(sentences, start=1):
        temp_seg = TranscriptSegment(
            id=f"seg_{idx}",
            timestamp="",
            seconds=0.0,
            original_phrase=phrase,
            language=language,
            english_translation="",
            interpreted_instruction="",
            confidence="high",
            edited=False,
        )
        action_info = _classify_sentence_action(phrase)
        translation = _resolve_sentence_translation(temp_seg, action_info)
        is_unclear = bool(action_info.get("unclear"))
        segments.append(
            TranscriptSegment(
                id=f"seg_{idx}",
                timestamp="",
                seconds=0.0,
                original_phrase=phrase,
                language=language,
                english_translation=translation,
                interpreted_instruction=action_info["cooking_action"],
                confidence="low" if is_unclear else "high",
                uncertainty_note=(
                    action_info.get("uncertainty_note")
                    if is_unclear
                    else None
                ),
                edited=False,
            )
        )
    return segments


def extract_ingredients_from_transcript(segments: List[TranscriptSegment]) -> List[IngredientItem]:
    """
    Extract mentioned Indian/Punjabi/Hindi/English ingredients from transcript lines while keeping
    quantities marked as 'Needs confirmation' so nothing is ever invented.
    """
    full_text = " ".join(s.original_phrase for s in segments).lower()
    masked_text = full_text
    detected: List[IngredientItem] = []

    for eng_name, reg_name, category, keywords in _DETECTABLE_INGREDIENTS:
        if any(_keyword_matches_text(kw, masked_text) for kw in keywords):
            if eng_name == "Desi Ghee" and not _keyword_matches_text("desi ghee", full_text):
                resolved_name = "Ghee"
            elif eng_name == "Curd" and _keyword_matches_text("yogurt", full_text) and not _keyword_matches_text("curd", full_text):
                resolved_name = "Yogurt"
            else:
                resolved_name = eng_name

            if eng_name in _MASK_COMPOUND_ING_NAMES:
                for kw in keywords:
                    if kw.isascii():
                        masked_text = re.sub(rf"\b{re.escape(kw)}\b", " ", masked_text)
                    else:
                        masked_text = masked_text.replace(kw, " ")

            detected.append(
                IngredientItem(
                    id=f"ing_{uuid.uuid4().hex[:6]}",
                    name=resolved_name,
                    regional_name=reg_name,
                    category=category,
                    confidence="medium",
                    confidence_score=None,
                    estimated_quantity="Needs confirmation",
                    unit=None,
                    quantity_source="needs_confirmation",
                    visual_description="Mentioned in voice dictation / transcript; confirm quantity with the cook.",
                    form="uncertain",
                    needs_confirmation=True,
                    uncertain_label=None,
                    confirmed=False,
                )
            )
    return detected


class WisprFlowService:
    """
    Optional Python adapter for `wisprflow-sdk` uploaded audio transcription, plus
    conversion of live Wispr Flow dictation or uploaded transcripts into recipes.
    """

    def __init__(self) -> None:
        self.settings = get_settings()

    def _store_path(self) -> Path:
        return self.settings.storage_path / "db" / "transcriptions.json"

    def _read_records(self) -> Dict[str, Any]:
        path = self._store_path()
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_records(self, records: Dict[str, Any]) -> None:
        self._store_path().write_text(
            json.dumps(records, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _import_wispr_client_cls(self):
        from wisprflow_sdk import WisprClient  # type: ignore[import-not-found]

        return WisprClient

    def get_sdk_status(self) -> Dict[str, Any]:
        """
        Inspect Wispr Flow live-dictation support and optional `wisprflow-sdk` compatibility
        without patching or modifying any installed Wispr Flow application.
        """
        sdk_info = check_wispr_sdk_available()
        ffmpeg_info = check_ffmpeg_available()
        enabled = self.settings.enable_wispr_flow_sdk

        auth_info: Optional[Dict[str, Any]] = None
        if enabled and sdk_info.get("installed"):
            try:
                client_cls = self._import_wispr_client_cls()
                raw_auth = client_cls().auth_status()
                # Sanitize auth response so tokens are never returned
                auth_info = {
                    "ok": bool(raw_auth.get("ok")),
                    "status": raw_auth.get("status", "unknown"),
                }
            except Exception as exc:
                auth_info = {"ok": False, "status": "error", "detail": str(exc)}

        return {
            "live_dictation": {
                "supported": True,
                "platform": "Windows",
                "mode": "os_focused_text_input",
                "languages": ["Punjabi", "Hindi", "English"],
            },
            "uploaded_audio_sdk": {
                "enabled": enabled,
                **sdk_info,
                "ffmpeg_available": ffmpeg_info.get("available", False),
                "ffmpeg_provider": ffmpeg_info.get("provider"),
                "auth_status": auth_info,
                "auto_patch_disabled": True,
                "limitation_note": (
                    "wisprflow-sdk is an unofficial community wrapper that depends on an active "
                    "Wispr Flow desktop session on Windows. Andaaz Se never auto-patches Wispr Flow."
                ),
            },
        }

    def _resolve_local_audio_path(self, asset: Dict[str, Any]) -> Path:
        """Locate uploaded audio file locally or download privately from S3 into local cache."""
        filename = Path(str(asset.get("filename") or "audio.m4a")).name
        local_candidate = self.settings.storage_path / "audio" / filename
        if local_candidate.exists():
            return local_candidate

        s3_key = asset.get("s3_key")
        raw_bytes = S3Service().read_local_or_s3_bytes(str(local_candidate), s3_key)
        if not raw_bytes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Audio bytes for asset '{asset.get('asset_id')}' could not be read from local storage or S3.",
            )
        local_candidate.parent.mkdir(parents=True, exist_ok=True)
        local_candidate.write_bytes(raw_bytes)
        return local_candidate

    def _save_transcription_record(self, resp: WisprTranscriptionResponse) -> WisprTranscriptionResponse:
        records = self._read_records()
        records[resp.asset_id] = resp.model_dump()
        self._write_records(records)
        return resp

    def transcribe_audio_asset(
        self,
        asset_id: str,
        language: str = "Punjabi",
    ) -> WisprTranscriptionResponse:
        """
        Transcribe an uploaded audio asset via optional `wisprflow-sdk`.
        Never generates fake transcripts; retains the uploaded recording on any failure.
        """
        asset = S3Service().get_media_asset(asset_id)
        if not asset:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Audio asset '{asset_id}' not found.",
            )
        if asset.get("media_type") != "audio":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Asset '{asset_id}' has media_type='{asset.get('media_type')}', expected 'audio'.",
            )

        base_resp = WisprTranscriptionResponse(
            asset_id=asset_id,
            status="FAILED",
            language=language,
            s3_bucket=asset.get("s3_bucket"),
            s3_key=asset.get("s3_key"),
            storage_mode="aws" if asset.get("storage_mode") == "aws" else "local",
            recording_retained=True,
            retry_available=True,
        )

        if not self.settings.enable_wispr_flow_sdk:
            msg = (
                "Uploaded audio transcription via Wispr Flow SDK is disabled (ENABLE_WISPR_FLOW_SDK=false). "
                "Your uploaded recording is retained for retry, or you can use Live Voice Dictation directly in the form."
            )
            base_resp.error = msg
            self._save_transcription_record(base_resp)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg)

        try:
            client_cls = self._import_wispr_client_cls()
        except ImportError as exc:
            msg = (
                "Optional package 'wisprflow-sdk' is not installed on the backend. "
                "Install it manually if your Wispr Flow Windows desktop session is configured; "
                "your uploaded recording has been retained for retry."
            )
            base_resp.error = msg
            self._save_transcription_record(base_resp)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg) from exc

        try:
            client = client_cls()
            auth = client.auth_status()
        except Exception as exc:
            msg = (
                f"Wispr Flow SDK authentication check failed: {exc}. "
                "Ensure Wispr Flow desktop is installed and logged in. Your recording is retained for retry."
            )
            logger.error(f"Wispr Flow auth check error for asset={asset_id}: {exc}")
            base_resp.error = msg
            self._save_transcription_record(base_resp)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg) from exc

        if not isinstance(auth, dict) or not auth.get("ok"):
            status_str = auth.get("status", "unauthenticated") if isinstance(auth, dict) else "unauthenticated"
            msg = (
                f"Wispr Flow desktop session is not authenticated ({status_str}). "
                "Open and sign into Wispr Flow desktop (Andaaz Se never auto-patches it), then retry. "
                "Your uploaded recording is retained."
            )
            base_resp.error = msg
            self._save_transcription_record(base_resp)
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=msg)

        audio_path = self._resolve_local_audio_path(asset)
        langs = WISPR_LANGUAGE_MAP.get(language, ["en", "hien"])

        try:
            result = client.transcribe(str(audio_path), languages=langs)
            final_text = str(getattr(result, "final", "") or "").strip()
            raw_text = str(getattr(result, "raw", "") or "").strip() or None
            formatted_text = str(getattr(result, "formatted", "") or "").strip() or None
            if not final_text:
                raise ValueError("Wispr Flow SDK returned an empty transcript.")
        except HTTPException:
            raise
        except Exception as exc:
            msg = (
                f"Wispr Flow SDK transcription failed: {exc}. "
                "Your uploaded recording is retained so you can retry."
            )
            logger.error(f"Wispr Flow transcription error for asset={asset_id}: {exc}")
            base_resp.error = msg
            self._save_transcription_record(base_resp)
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=msg) from exc

        segments = parse_transcript_text_to_segments(final_text, language=language)
        completed = WisprTranscriptionResponse(
            asset_id=asset_id,
            status="COMPLETED",
            language=language,
            transcript_text=final_text,
            raw_text=raw_text,
            formatted_text=formatted_text,
            segments=segments,
            s3_bucket=asset.get("s3_bucket"),
            s3_key=asset.get("s3_key"),
            storage_mode="aws" if asset.get("storage_mode") == "aws" else "local",
            recording_retained=True,
            retry_available=False,
            error=None,
            updated_at=utc_now_iso(),
        )
        return self._save_transcription_record(completed)

    def get_transcription(self, asset_id: str) -> WisprTranscriptionResponse:
        """Retrieve persisted Wispr Flow transcription status/result for an uploaded audio asset."""
        asset = S3Service().get_media_asset(asset_id)
        if not asset:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Audio asset '{asset_id}' not found.",
            )
        records = self._read_records()
        raw = records.get(asset_id)
        if not raw:
            return WisprTranscriptionResponse(
                asset_id=asset_id,
                status="NOT_STARTED",
                s3_bucket=asset.get("s3_bucket"),
                s3_key=asset.get("s3_key"),
                storage_mode="aws" if asset.get("storage_mode") == "aws" else "local",
                recording_retained=True,
                retry_available=True,
            )
        return WisprTranscriptionResponse.model_validate(raw)

    def convert_transcript_to_recipe(self, req: RecipeFromTranscriptRequest) -> RecipeDocument:
        """
        Convert live Wispr Flow dictation or uploaded audio transcript into a structured
        RecipeDocument preserving traditional Punjabi/Hindi expressions without inventing quantities.
        """
        from app.agents.recipe_agent import RecipeStrandsAgent
        from app.services.recipe_service import RecipeService

        segments = parse_transcript_text_to_segments(req.transcript_text, language=req.language)
        if not segments:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Please provide non-empty dictated or transcribed cooking instructions.",
            )

        if req.confirmed_ingredients_provided or req.confirmed_ingredients:
            ingredients = req.confirmed_ingredients
        else:
            ingredients = extract_ingredients_from_transcript(segments)

        media_assets: List[RecipeMediaAsset] = []
        if req.asset_id:
            asset_dict = S3Service().get_media_asset(req.asset_id)
            if asset_dict:
                media_assets.append(RecipeMediaAsset.model_validate(asset_dict))

        recipe_service = RecipeService()
        recipe_id = recipe_service.generate_new_recipe_id()
        source_label = (
            "wispr_flow_live_dictation"
            if req.source_type == "live_dictation"
            else ("wispr_flow_sdk_audio" if req.source_type == "wispr_sdk_audio" else "user_edited_transcript")
        )

        doc = RecipeStrandsAgent().generate_recipe(
            recipe_id=recipe_id,
            recipe_name=req.recipe_name,
            language=req.language,
            cuisine=req.cuisine,
            category=req.category,
            description=req.description,
            ingredients=ingredients,
            transcript=segments,
            frames=[],
            use_demo_fallback=not self.settings.is_bedrock_enabled,
            force_is_demo=False,
            analysis_source_override=source_label,
        )
        if req.family_tips and req.family_tips.strip():
            doc.story_note = req.family_tips.strip()
        if media_assets:
            doc.media_assets = media_assets

        return recipe_service.save_recipe(doc)
