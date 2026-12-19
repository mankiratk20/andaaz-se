"""Pydantic domain models for Andaaz Se."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


ConfidenceLevel = Literal["high", "medium", "low", "uncertain"]
IngredientForm = Literal["raw", "cooked", "uncertain"]
QuantityCertainty = Literal["Confirmed", "Estimated", "Unknown"]
SupportedLanguage = Literal["Punjabi", "Hindi", "English"]


class IngredientItem(BaseModel):
    """Represents a detected or user-confirmed ingredient."""

    id: str = Field(..., description="Unique ingredient row identifier.")
    name: str = Field(..., min_length=1, max_length=120)
    regional_name: Optional[str] = Field(
        default=None,
        description="Optional Punjabi/Hindi regional name (e.g. Gajar, Ghee, Elaichi).",
    )
    category: str = Field(default="General", max_length=80)
    confidence: ConfidenceLevel = "medium"
    confidence_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Present only when returned by a real model; otherwise None ('Not available').",
    )
    estimated_quantity: Optional[str] = Field(
        default="Needs confirmation",
        description="Populated only when visually supportable or user-confirmed; otherwise 'Needs confirmation'.",
    )
    unit: Optional[str] = Field(default=None, max_length=40)
    quantity_source: Literal["visual_observation", "user_confirmed", "needs_confirmation"] = (
        "needs_confirmation"
    )
    visual_description: str = Field(
        default="",
        description="Objective visual cue observed in the photo or frame.",
    )
    form: IngredientForm = "uncertain"
    needs_confirmation: bool = True
    uncertain_label: Optional[str] = Field(
        default=None,
        description="Set to 'Uncertain — please confirm' when confidence is low/uncertain.",
    )
    confirmed: bool = False


class TranscriptSegment(BaseModel):
    """Timestamped spoken cooking instruction with preserved original phrase."""

    id: str
    timestamp: str = Field(..., description="MM:SS formatted timestamp.")
    seconds: float = Field(default=0.0, ge=0.0)
    original_phrase: str
    language: str = "Punjabi"
    english_translation: str = ""
    interpreted_instruction: str = ""
    confidence: ConfidenceLevel = "medium"
    uncertainty_note: Optional[str] = None
    edited: bool = False


class CookingFrameObservation(BaseModel):
    """Visual analysis of a video frame aligned to the cooking timeline."""

    frame_index: int = Field(..., ge=0)
    timestamp: str
    seconds: float = Field(default=0.0, ge=0.0)
    image_url: Optional[str] = None
    s3_key: Optional[str] = None
    visual_observation: str
    cooking_stage: str
    matched_transcript_id: Optional[str] = None
    spoken_instruction: Optional[str] = None
    uncertainty_flag: bool = False
    uncertainty_note: Optional[str] = None
    confidence: ConfidenceLevel = "medium"


class TraditionalWisdomItem(BaseModel):
    """Preserved informal traditional measurement or cooking expression."""

    original_expression: str
    preserved_expressions: List[str] = Field(
        default_factory=list,
        description="Matched traditional idioms preserved from this instruction (e.g. 'Thoda jeha', 'Andaze naal').",
    )
    language: str = "Punjabi"
    simple_translation: str
    cooking_action: str = ""
    action_type: str = ""
    what_cook_means: str
    visual_cooking_cue: str
    cooking_stage: Optional[str] = None
    quantity_certainty: QuantityCertainty = "Unknown"
    quantity_note: str = "Unspecified; needs confirmation."
    certainty_reason: str = ""
    confirmation_prompt: Optional[str] = None
    ingredient_or_action: str = ""
    timestamp: Optional[str] = None
    evidence_source: Literal["video_frame", "transcript_only", "sample_demo"] = "sample_demo"


class RecipeStep(BaseModel):
    """Beginner-friendly recipe step anchored to speech and visual evidence."""

    step_number: int = Field(..., ge=1)
    instruction: str
    ingredient_used: Optional[str] = None
    ingredients_used: List[str] = Field(default_factory=list)
    cooking_stage: str = ""
    visual_cue: str = ""
    visual_source: Literal["video_frame", "sample_demo", "none"] = "none"
    visual_reference_url: Optional[str] = None
    original_phrase: Optional[str] = None
    cooking_tip: str = ""
    unverified_notes: List[str] = Field(default_factory=list)
    approximate_duration: Optional[str] = Field(
        default=None,
        description="Only set when directly supported by recording or user confirmation.",
    )
    duration_supported_by_recording: bool = False
    timestamp: Optional[str] = None
    needs_confirmation: bool = False


class RecipeMediaAsset(BaseModel):
    """Metadata and private storage location for recipe audio, image, or video files."""

    asset_id: str
    recipe_id: Optional[str] = None
    media_type: Literal["audio", "image", "video"]
    filename: str
    content_type: str
    size_bytes: int
    storage_mode: Literal["local", "aws"]
    s3_bucket: Optional[str] = None
    s3_key: Optional[str] = None
    s3_region: Optional[str] = None
    media_url: str
    description: str = ""
    uploaded_at: str = Field(default_factory=utc_now_iso)


class RecipeDocument(BaseModel):
    """Complete structured family recipe persisted in DynamoDB or local store."""

    recipe_id: str
    recipe_name: str = Field(..., min_length=1, max_length=160)
    language: str = "Punjabi"
    cuisine: str = "Punjabi / North Indian"
    category: str = "Dessert"
    description: str = ""
    story_note: str = ""
    mode: Literal["local", "aws"] = "local"
    is_demo: bool = False
    analysis_source: str = "local_sample_fallback"
    video_filename: Optional[str] = None
    video_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    media_assets: List[RecipeMediaAsset] = Field(default_factory=list)
    ingredients: List[IngredientItem] = Field(default_factory=list)
    transcript: List[TranscriptSegment] = Field(default_factory=list)
    cooking_timeline: List[CookingFrameObservation] = Field(default_factory=list)
    steps: List[RecipeStep] = Field(default_factory=list)
    traditional_wisdom: List[TraditionalWisdomItem] = Field(default_factory=list)
    unassigned_ingredients: List[str] = Field(
        default_factory=list,
        description="Supplied ingredients not mentioned in spoken steps, tracked without inventing steps.",
    )
    uncertain_details: List[str] = Field(default_factory=list)
    confirmed_by_user: bool = False
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ProcessingStageStatus(BaseModel):
    """Single stage in the real backend processing pipeline."""

    key: str
    label: str
    status: Literal["pending", "in_progress", "completed", "failed"] = "pending"
    detail: Optional[str] = None
    updated_at: Optional[str] = None


class ProcessingJobStatus(BaseModel):
    """Tracks asynchronous cooking video processing progress."""

    job_id: str
    recipe_id: Optional[str] = None
    recipe_name: str
    language: str = "Punjabi"
    description: str = ""
    status: Literal["queued", "processing", "completed", "failed"] = "queued"
    current_stage: str = "video_uploaded"
    progress_pct: int = Field(default=0, ge=0, le=100)
    stages: List[ProcessingStageStatus] = Field(default_factory=list)
    mode: Literal["local", "aws"] = "local"
    is_demo: bool = False
    analysis_source: str = "local_sample_fallback"
    video_id: Optional[str] = None
    video_url: Optional[str] = None
    error: Optional[str] = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class UploadResponse(BaseModel):
    """Response returned after uploading a video, audio, or image file."""

    media_id: str
    media_type: Literal["video", "audio", "image"]
    filename: str
    content_type: str
    size_bytes: int
    storage_mode: Literal["local", "aws"]
    s3_bucket: Optional[str] = None
    s3_key: Optional[str] = None
    s3_region: Optional[str] = None
    recipe_id: Optional[str] = None
    media_url: str
    metadata: Dict[str, Any] = Field(default_factory=dict)


class PresignRequest(BaseModel):
    filename: str
    content_type: str
    media_type: Literal["video", "audio", "image"] = "video"
    recipe_id: Optional[str] = None


class IngredientAnalysisResponse(BaseModel):
    """Response from AI ingredient recognition."""

    analysis_id: str
    source_type: Literal["image", "video_frame", "sample"] = "image"
    preview_url: Optional[str] = None
    mode: Literal["local", "aws"] = "local"
    is_demo: bool = False
    analysis_source: str
    model_used: Optional[str] = None
    disclaimer: str = (
        "Visual analysis cannot guarantee exact weights or volumes from a photograph alone. "
        "Uncertain quantities and items are marked for confirmation."
    )
    ingredients: List[IngredientItem] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)


class IngredientConfirmationRequest(BaseModel):
    """Allows users to confirm, edit, add, or remove detected ingredients."""

    ingredients: List[IngredientItem]
    notes: Optional[List[str]] = None


class RecipeGenerateRequest(BaseModel):
    """Triggers full video-to-recipe generation or direct Strands agent synthesis."""

    recipe_name: str = Field(..., min_length=1, max_length=160)
    language: str = "Punjabi"
    cuisine: str = "Punjabi / North Indian"
    category: str = "Traditional Family Recipe"
    description: str = ""
    video_id: Optional[str] = None
    video_filename: Optional[str] = None
    video_url: Optional[str] = None
    s3_key: Optional[str] = None
    confirmed_ingredients: List[IngredientItem] = Field(default_factory=list)
    confirmed_ingredients_provided: bool = False
    dictated_instructions: Optional[str] = None
    family_tips: Optional[str] = None
    transcript_overrides: Optional[List[TranscriptSegment]] = None
    use_demo_scenario: bool = False


class RecipeUpdateRequest(BaseModel):
    """Partial or full update to a saved family recipe."""

    recipe_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    language: Optional[str] = None
    cuisine: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    story_note: Optional[str] = None
    thumbnail_url: Optional[str] = None
    ingredients: Optional[List[IngredientItem]] = None
    transcript: Optional[List[TranscriptSegment]] = None
    cooking_timeline: Optional[List[CookingFrameObservation]] = None
    steps: Optional[List[RecipeStep]] = None
    traditional_wisdom: Optional[List[TraditionalWisdomItem]] = None
    uncertain_details: Optional[List[str]] = None
    confirmed_by_user: Optional[bool] = None


class TranscriptUpdateRequest(BaseModel):
    """Allows user correction of an inaccurate transcript segment."""

    transcript: List[TranscriptSegment]
    recipe_id: Optional[str] = None


class WisprTranscriptionResponse(BaseModel):
    """
    Uploaded audio transcription status & output using the optional `wisprflow-sdk` adapter.
    Retains the uploaded recording on failure so users can retry without re-uploading.
    """

    asset_id: str
    status: Literal["NOT_STARTED", "COMPLETED", "FAILED"] = "NOT_STARTED"
    language: str = "Punjabi"
    transcript_text: Optional[str] = None
    raw_text: Optional[str] = None
    formatted_text: Optional[str] = None
    segments: List[TranscriptSegment] = Field(default_factory=list)
    s3_bucket: Optional[str] = None
    s3_key: Optional[str] = None
    storage_mode: Literal["local", "aws"] = "local"
    recording_retained: bool = True
    retry_available: bool = True
    error: Optional[str] = None
    adapter_note: str = (
        "Uses the optional community-maintained wisprflow-sdk adapter when installed and enabled. "
        "Never generates fake transcripts on SDK or authentication failure."
    )
    updated_at: str = Field(default_factory=utc_now_iso)


class RecipeFromTranscriptRequest(BaseModel):
    """Convert live Wispr Flow dictation or uploaded audio transcript into a structured recipe."""

    recipe_name: str = Field(..., min_length=1, max_length=160)
    language: str = "Punjabi"
    cuisine: str = "Punjabi / North Indian"
    category: str = "Traditional Family Recipe"
    description: str = ""
    family_tips: str = ""
    transcript_text: str = Field(..., min_length=3)
    source_type: Literal["live_dictation", "wispr_sdk_audio", "edited_transcript"] = "live_dictation"
    asset_id: Optional[str] = None
    confirmed_ingredients: List[IngredientItem] = Field(default_factory=list)
    confirmed_ingredients_provided: bool = False


class DashboardSummary(BaseModel):
    """Summary metrics displayed on the Recipe Dashboard."""

    total_recipes: int
    confirmed_recipes: int
    demo_recipes: int
    ingredient_analyses_count: int
    active_jobs_count: int
    recent_recipes: List[RecipeDocument] = Field(default_factory=list)
    recent_jobs: List[ProcessingJobStatus] = Field(default_factory=list)
    recent_ingredient_analyses: List[IngredientAnalysisResponse] = Field(default_factory=list)
