"""
Asynchronous Video-to-Recipe Processing Pipeline for Andaaz Se.

Executes real backend stages and reports truthful stage-by-stage progress:
1. Video uploaded
2. Speech transcription (FFmpeg audio extraction + Amazon Transcribe / local fallback)
3. Ingredient recognition (Bedrock multimodal / user-confirmed list)
4. Cooking-stage analysis (FFmpeg frame extraction + Bedrock multimodal analysis)
5. AI recipe generation (Strands Agent orchestration + JSON validation)
6. Recipe ready (Saved to DynamoDB / local repository)
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.agents.recipe_agent import RecipeStrandsAgent
from app.config import check_aws_credentials_available, get_settings
from app.models.recipe import (
    ProcessingJobStatus,
    ProcessingStageStatus,
    RecipeDocument,
    RecipeGenerateRequest,
    RecipeMediaAsset,
    utc_now_iso,
)
from app.services.bedrock_service import BedrockService, sample_gajar_halwa_ingredients
from app.services.recipe_service import RecipeService, _from_dynamo_safe, _to_dynamo_safe
from app.services.s3_service import StorageService
from app.services.video_service import VideoService
from app.services.video_transcription_service import VideoTranscriptionService
from app.services.wispr_service import (
    WisprFlowService,
    build_demo_gajar_halwa_transcript,
    extract_ingredients_from_transcript,
    parse_transcript_text_to_segments,
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

PIPELINE_STAGES = [
    ("video_uploaded", "Video uploaded"),
    ("speech_transcription", "Speech transcription"),
    ("ingredient_recognition", "Ingredient recognition"),
    ("cooking_stage_analysis", "Cooking-stage analysis"),
    ("ai_recipe_generation", "AI recipe generation"),
    ("recipe_ready", "Recipe ready"),
]


class ProcessingService:
    """Manages async video processing jobs and persists real stage progress."""

    _jobs: Dict[str, ProcessingJobStatus] = {}

    def __init__(self) -> None:
        self.settings = get_settings()
        self.video_service = VideoService()
        self.video_transcription_service = VideoTranscriptionService()
        self.wispr_service = WisprFlowService()
        self.bedrock_service = BedrockService()
        self.agent = RecipeStrandsAgent()
        self.recipe_service = RecipeService()
        self._load_persisted_jobs()

    def _jobs_file(self) -> Path:
        return self.settings.storage_path / "db" / "processing_jobs.json"

    def _use_dynamodb(self) -> bool:
        return self.settings.is_dynamodb_enabled and check_aws_credentials_available().get("available", False)

    def _dynamo_jobs_table(self):
        import boto3

        ddb = boto3.resource("dynamodb", region_name=self.settings.aws_region)
        return ddb.Table(self.settings.dynamodb_jobs_table)

    def _load_persisted_jobs(self) -> None:
        if self.settings.is_aws_mode or ProcessingService._jobs:
            return
        path = self._jobs_file()
        if path.exists():
            try:
                rows = json.loads(path.read_text(encoding="utf-8"))
                for row in rows:
                    job = ProcessingJobStatus.model_validate(row)
                    ProcessingService._jobs[job.job_id] = job
            except Exception:
                pass

    def _persist_job(self, job: ProcessingJobStatus) -> None:
        ProcessingService._jobs[job.job_id] = job
        if self._use_dynamodb():
            try:
                self._dynamo_jobs_table().put_item(Item=_to_dynamo_safe(job.model_dump()))
                return
            except Exception as exc:
                if self.settings.is_aws_mode:
                    logger.error(f"DynamoDB _persist_job failed in AWS mode: {exc}")
                    raise
                logger.warning(f"DynamoDB _persist_job fallback to local file: {exc}")

        if self.settings.is_aws_mode:
            return

        rows = [
            j.model_dump()
            for j in sorted(
                ProcessingService._jobs.values(),
                key=lambda x: x.created_at,
                reverse=True,
            )[:40]
        ]
        self._jobs_file().write_text(
            json.dumps(rows, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _use_aws(self) -> bool:
        return self.settings.is_aws_mode and check_aws_credentials_available().get("available", False)

    def _bedrock_active(self) -> bool:
        return self.bedrock_service._use_aws()

    @staticmethod
    def _build_initial_stages() -> List[ProcessingStageStatus]:
        now = utc_now_iso()
        return [
            ProcessingStageStatus(
                key=key,
                label=label,
                status="completed" if key == "video_uploaded" else "pending",
                detail="Received by backend." if key == "video_uploaded" else None,
                updated_at=now if key == "video_uploaded" else None,
            )
            for key, label in PIPELINE_STAGES
        ]

    def _set_stage(
        self,
        job: ProcessingJobStatus,
        stage_key: str,
        stage_status: str,
        progress_pct: int,
        detail: Optional[str] = None,
    ) -> None:
        now = utc_now_iso()
        job.current_stage = stage_key
        job.progress_pct = progress_pct
        job.updated_at = now
        for st in job.stages:
            if st.key == stage_key:
                st.status = stage_status  # type: ignore[assignment]
                if detail:
                    st.detail = detail
                st.updated_at = now
        self._persist_job(job)

    def create_job(self, req: RecipeGenerateRequest) -> ProcessingJobStatus:
        job_id = f"job_{uuid.uuid4().hex[:10]}"
        recipe_id = self.recipe_service.generate_new_recipe_id()
        is_demo_job = bool(req.use_demo_scenario)

        job = ProcessingJobStatus(
            job_id=job_id,
            recipe_id=recipe_id,
            recipe_name=req.recipe_name,
            language=req.language,
            description=req.description,
            status="queued",
            current_stage="video_uploaded",
            progress_pct=15,
            stages=self._build_initial_stages(),
            mode="aws" if self._use_aws() else "local",
            is_demo=is_demo_job,
            analysis_source="local_sample_demo" if is_demo_job else "user_instructions_pipeline",
            video_id=req.video_id,
            video_url=req.video_url,
        )
        self._persist_job(job)
        return job

    def get_job(self, job_id: str) -> Optional[ProcessingJobStatus]:
        if self._use_dynamodb():
            try:
                resp = self._dynamo_jobs_table().get_item(Key={"job_id": job_id})
                item = resp.get("Item")
                if item:
                    job = ProcessingJobStatus.model_validate(_from_dynamo_safe(item))
                    ProcessingService._jobs[job_id] = job
                    return job
            except Exception as exc:
                logger.warning(f"DynamoDB get_job lookup failed: {exc}")
        return ProcessingService._jobs.get(job_id)

    def list_jobs(self) -> List[ProcessingJobStatus]:
        if self._use_dynamodb():
            try:
                table = self._dynamo_jobs_table()
                raw_items: List[Dict[str, Any]] = []
                resp = table.scan()
                raw_items.extend(resp.get("Items", []))
                while "LastEvaluatedKey" in resp:
                    resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
                    raw_items.extend(resp.get("Items", []))
                jobs = [ProcessingJobStatus.model_validate(_from_dynamo_safe(r)) for r in raw_items]
                jobs.sort(key=lambda j: j.created_at, reverse=True)
                return jobs[:40]
            except Exception as exc:
                logger.warning(f"DynamoDB list_jobs lookup failed: {exc}")
        jobs = list(ProcessingService._jobs.values())
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return jobs

    def _resolve_video_path(self, req: RecipeGenerateRequest) -> Optional[Path]:
        if req.video_filename:
            candidate = self.settings.storage_path / "videos" / Path(req.video_filename).name
            if candidate.exists():
                return candidate
        if req.video_url and "/api/media/videos/" in req.video_url:
            fname = req.video_url.split("/api/media/videos/")[-1].split("?")[0]
            candidate = self.settings.storage_path / "videos" / Path(fname).name
            if candidate.exists():
                return candidate
        if req.s3_key:
            try:
                raw_bytes = StorageService().read_local_or_s3_bytes(None, req.s3_key)
                if raw_bytes:
                    safe_name = Path(req.video_filename or req.s3_key).name or "source_video.mp4"
                    cache_path = self.settings.storage_path / "videos" / safe_name
                    cache_path.parent.mkdir(parents=True, exist_ok=True)
                    cache_path.write_bytes(raw_bytes)
                    return cache_path
            except Exception as exc:
                logger.warning(f"Unable to hydrate video from S3 key {req.s3_key}: {exc}")
        return None

    async def run_pipeline(self, job_id: str, req: RecipeGenerateRequest) -> RecipeDocument:
        """Execute the multi-stage video-to-recipe pipeline asynchronously."""
        job = self.get_job(job_id)
        if not job:
            raise ValueError(f"Unknown job_id: {job_id}")

        job.status = "processing"
        self._persist_job(job)

        try:
            video_path = self._resolve_video_path(req)
            is_demo_job = bool(req.use_demo_scenario)

            # Stage 2: Speech transcription / Wispr instructions
            self._set_stage(
                job,
                "speech_transcription",
                "in_progress",
                25,
                "Checking audio track and spoken/dictated instructions...",
            )
            audio_s3_key = req.s3_key
            extracted_audio_info: Optional[Dict[str, Any]] = None
            if video_path and video_path.exists():
                audio_info = await asyncio.to_thread(
                    self.video_service.extract_audio, video_path, job_id
                )
                extracted_audio_info = audio_info
                if audio_info.get("extracted") and audio_info.get("s3_key"):
                    audio_s3_key = audio_info["s3_key"]

            transcript_segments = []
            if is_demo_job:
                transcript_segments = build_demo_gajar_halwa_transcript(req.language)
                transcribe_source = "local_sample_demo"
            elif req.transcript_overrides:
                transcript_segments = req.transcript_overrides
                transcribe_source = "user_edited_transcript"
            elif req.dictated_instructions and req.dictated_instructions.strip():
                transcript_segments = parse_transcript_text_to_segments(
                    req.dictated_instructions, language=req.language
                )
                transcribe_source = "wispr_flow_live_dictation"
            elif (
                self.settings.enable_wispr_flow_sdk
                and extracted_audio_info
                and extracted_audio_info.get("extracted")
                and extracted_audio_info.get("local_path")
            ):
                audio_target = Path(extracted_audio_info["local_path"])
                from app.services.s3_service import S3Service

                temp_asset = S3Service().save_media_asset(
                    {
                        "asset_id": f"vid_aud_{job_id}",
                        "media_type": "audio",
                        "filename": audio_target.name,
                        "content_type": "audio/wav",
                        "size_bytes": audio_target.stat().st_size,
                        "storage_mode": "local",
                        "s3_key": audio_s3_key,
                    }
                )
                try:
                    wispr_res = await asyncio.to_thread(
                        self.wispr_service.transcribe_audio_asset,
                        temp_asset["asset_id"],
                        req.language,
                    )
                    transcript_segments = wispr_res.segments
                    transcribe_source = "wispr_flow_sdk"
                except Exception as exc:
                    logger.warning(f"Wispr audio transcription unavailable for job {job_id}: {exc}")
                    transcribe_source = "no_spoken_transcript"
            elif (
                self.settings.enable_local_whisper
                and extracted_audio_info
                and extracted_audio_info.get("extracted")
                and extracted_audio_info.get("local_path")
            ):
                audio_target = Path(extracted_audio_info["local_path"])
                self._set_stage(
                    job,
                    "speech_transcription",
                    "in_progress",
                    32,
                    "Transcribing spoken cooking instructions from video audio...",
                )
                try:
                    whisper_res = await asyncio.to_thread(
                        self.video_transcription_service.transcribe_video_audio,
                        audio_target,
                        req.language,
                    )
                    transcript_segments = whisper_res.get("segments") or []
                    if transcript_segments:
                        detected_lang = whisper_res.get("detected_language") or "auto"
                        transcribe_source = f"offline_whisper_{detected_lang}"
                    else:
                        transcribe_source = "no_spoken_speech_detected"
                except Exception as exc:
                    logger.warning(f"Offline video transcription failed for job {job_id}: {exc}")
                    transcribe_source = "transcription_error"
            else:
                transcribe_source = "no_spoken_transcript"

            self._set_stage(
                job,
                "speech_transcription",
                "completed",
                42,
                (
                    f"Prepared {len(transcript_segments)} timestamped phrases ({transcribe_source})."
                    if transcript_segments
                    else "No spoken speech transcript obtained; extracting video keyframes..."
                ),
            )

            # Stage 3: Ingredient recognition & FFmpeg keyframe extraction (saved privately to S3 when configured)
            self._set_stage(
                job,
                "ingredient_recognition",
                "in_progress",
                55,
                "Extracting FFmpeg video keyframes and gathering confirmed ingredients...",
            )

            extracted_frames: List[Dict[str, Any]] = []
            if video_path and video_path.exists():
                extracted_frames = await asyncio.to_thread(
                    self.video_service.extract_frames, video_path, job_id, 6
                )

            # Never generate an unrelated demo recipe for a user's upload without spoken/written instructions
            if not is_demo_job and not transcript_segments:
                if not video_path or not video_path.exists():
                    raise ValueError(
                        "Uploaded video file was not found and no cooking instructions were provided. "
                        "Please re-upload your video or enter/dictate the cooking instructions above."
                    )
                frame_note = (
                    f"{len(extracted_frames)} video frames were extracted and stored safely, "
                    if extracted_frames
                    else "No readable frames could be extracted, "
                )
                audio_was_extracted = bool(extracted_audio_info and extracted_audio_info.get("extracted"))
                audio_note = (
                    "An audio track was extracted from your video, but no clear spoken cooking words could be transcribed. "
                    if audio_was_extracted
                    else "No usable spoken audio track was found in this video. "
                )
                raise ValueError(
                    f"{audio_note}{frame_note}"
                    "Please enter or dictate the cooking instructions using Wispr Flow above, "
                    "then click Generate Recipe from Video again."
                )

            resolved_recipe_name = req.recipe_name
            resolved_description = req.description

            if is_demo_job:
                if req.confirmed_ingredients_provided or req.confirmed_ingredients:
                    ingredients = req.confirmed_ingredients
                    ing_detail = f"Using {len(ingredients)} user-reviewed ingredients."
                else:
                    ingredients = sample_gajar_halwa_ingredients()
                    ing_detail = f"Prepared {len(ingredients)} sample demo ingredients."
            else:
                if req.confirmed_ingredients_provided or req.confirmed_ingredients:
                    ingredients = req.confirmed_ingredients
                    ing_detail = f"Using {len(ingredients)} user-confirmed ingredients."
                else:
                    ingredients = extract_ingredients_from_transcript(transcript_segments)
                    ing_detail = (
                        f"Extracted {len(ingredients)} mentioned ingredients from provided instructions "
                        "(quantities marked for confirmation)."
                    )

            self._set_stage(job, "ingredient_recognition", "completed", 68, ing_detail)

            # Stage 4: Video frame timeline preparation (no invented visual claims)
            self._set_stage(
                job,
                "cooking_stage_analysis",
                "in_progress",
                76,
                f"Preparing {len(extracted_frames)} extracted video frames and aligning instructions...",
            )
            stage_res = await asyncio.to_thread(
                self.bedrock_service.analyze_cooking_frames,
                extracted_frames,
                transcript_segments,
                resolved_recipe_name,
                is_demo_job,
            )
            frame_observations = stage_res["observations"]

            self._set_stage(
                job,
                "cooking_stage_analysis",
                "completed",
                85,
                (
                    f"Aligned {len(frame_observations)} demo cooking stages."
                    if is_demo_job
                    else f"Saved {len(frame_observations)} extracted video frames ready for manual step linking."
                ),
            )

            # Stage 5: Structured recipe generation
            self._set_stage(
                job,
                "ai_recipe_generation",
                "in_progress",
                92,
                "Synthesizing structured steps and preserving traditional cooking wisdom...",
            )
            resolved_source = "local_sample_demo" if is_demo_job else transcribe_source
            recipe_doc = await asyncio.to_thread(
                self.agent.generate_recipe,
                job.recipe_id or self.recipe_service.generate_new_recipe_id(),
                resolved_recipe_name,
                req.language,
                req.cuisine,
                req.category,
                resolved_description,
                ingredients,
                transcript_segments,
                frame_observations,
                req.video_filename,
                req.video_url,
                is_demo_job,
                is_demo_job,
                resolved_source,
                None,
            )
            if not recipe_doc.steps:
                raise ValueError(
                    "No verifiable cooking steps could be produced from the uploaded media. "
                    "Please provide spoken or written cooking instructions and try again."
                )
            if req.family_tips and req.family_tips.strip():
                recipe_doc.story_note = req.family_tips.strip()
            self._set_stage(
                job,
                "ai_recipe_generation",
                "completed",
                97,
                "Validated structured JSON recipe and preserved traditional expressions.",
            )

            # Attach uploaded video / extracted audio S3 keys and metadata if present
            media_assets: List[RecipeMediaAsset] = []
            if req.s3_key and req.video_filename:
                media_assets.append(
                    RecipeMediaAsset(
                        asset_id=req.video_id or f"vid_{uuid.uuid4().hex[:8]}",
                        recipe_id=recipe_doc.recipe_id,
                        media_type="video",
                        filename=req.video_filename,
                        content_type="video/mp4",
                        size_bytes=video_path.stat().st_size if video_path and video_path.exists() else 0,
                        storage_mode="aws",
                        s3_bucket=self.settings.s3_bucket_name,
                        s3_key=req.s3_key,
                        s3_region=self.settings.aws_region,
                        media_url=req.video_url or "",
                        description="Source cooking video",
                    )
                )
            if extracted_audio_info and extracted_audio_info.get("extracted") and extracted_audio_info.get("s3_key"):
                media_assets.append(
                    RecipeMediaAsset(
                        asset_id=f"aud_{uuid.uuid4().hex[:8]}",
                        recipe_id=recipe_doc.recipe_id,
                        media_type="audio",
                        filename=Path(extracted_audio_info["local_path"]).name,
                        content_type="audio/wav",
                        size_bytes=int(extracted_audio_info.get("size_bytes", 0)),
                        storage_mode="aws",
                        s3_bucket=self.settings.s3_bucket_name,
                        s3_key=extracted_audio_info["s3_key"],
                        s3_region=self.settings.aws_region,
                        media_url=extracted_audio_info.get("media_url", ""),
                        description="Extracted audio track",
                    )
                )
            if media_assets:
                recipe_doc.media_assets = media_assets

            # Stage 6: Save to DynamoDB / local repository
            saved = await asyncio.to_thread(self.recipe_service.save_recipe, recipe_doc)
            job.recipe_id = saved.recipe_id
            job.status = "completed"
            job.is_demo = saved.is_demo
            job.analysis_source = saved.analysis_source
            self._set_stage(
                job,
                "recipe_ready",
                "completed",
                100,
                f"Saved '{saved.recipe_name}' to Family Recipe Library.",
            )
            return saved
        except Exception as exc:
            logger.exception(f"Processing job {job_id} failed: {exc}")
            job.status = "failed"
            job.error = getattr(exc, "detail", None) or str(exc)
            self._set_stage(job, job.current_stage, "failed", job.progress_pct, job.error)
            raise
