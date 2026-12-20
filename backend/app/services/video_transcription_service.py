"""
Offline Spoken-Audio Transcription for Cooking Videos (`faster-whisper` on CPU).

Extracts spoken Punjabi, Hindi, and English cooking instructions directly from
uploaded cooking videos without Amazon Transcribe, Amazon Bedrock, or paid APIs.
"""

from __future__ import annotations

import re
import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.config import BASE_DIR, get_settings
from app.models.recipe import TranscriptSegment
from app.services.video_service import format_timestamp
from app.utils.logger import get_logger

logger = get_logger(__name__)

_WHISPER_LANG_CODE_MAP = {
    "en": "English",
    "hi": "Hindi",
    "pa": "Punjabi",
    "ur": "Hindi",
}


def _merge_whisper_chunks(raw_chunks: List[Tuple[float, str]]) -> List[Tuple[float, str]]:
    """
    Merge mid-sentence Whisper fragments into complete spoken sentences while
    preserving the authentic starting timestamp of each sentence.
    """
    merged: List[Tuple[float, str]] = []
    buf_start: Optional[float] = None
    buf_parts: List[str] = []

    def _flush() -> None:
        nonlocal buf_start, buf_parts
        if not buf_parts or buf_start is None:
            buf_start = None
            buf_parts = []
            return
        combined = re.sub(r"\s+", " ", " ".join(buf_parts)).strip()
        if combined:
            # If one long Whisper chunk holds multiple punctuated sentences, split cleanly
            sub_parts = [
                p.strip()
                for p in re.split(r"(?<!\b\d)(?<!\b\d\d)(?<=[.!?।])\s+", combined)
                if p.strip()
            ]
            for sp in sub_parts:
                cleaned = re.sub(r"^\s*\d+[\.\)]\s*", "", sp).strip()
                if cleaned:
                    merged.append((buf_start, cleaned))
        buf_start = None
        buf_parts = []

    for start_sec, text in raw_chunks:
        clean = re.sub(r"\s+", " ", (text or "")).strip()
        if not clean:
            continue
        if buf_start is None:
            buf_start = max(0.0, float(start_sec))
        buf_parts.append(clean)
        joined = " ".join(buf_parts)
        if joined[-1] in ".!?।" or len(joined) >= 180:
            _flush()

    _flush()
    return merged


class VideoTranscriptionService:
    """Thread-safe lazy singleton wrapper around offline CTranslate2 `faster-whisper`."""

    _model: Any = None
    _loaded_key: Optional[Tuple[str, str]] = None

    def __init__(self) -> None:
        self.settings = get_settings()

    def _model_cache_dir(self) -> Path:
        raw = Path(self.settings.whisper_model_dir)
        if not raw.is_absolute():
            raw = (BASE_DIR / raw).resolve()
        raw.mkdir(parents=True, exist_ok=True)
        return raw

    @staticmethod
    def _load_pcm16_wav_as_float32(audio_path: Path):
        """
        Read FFmpeg-extracted 16kHz mono PCM16 WAV with stdlib `wave` + `numpy`.
        Bypasses PyAV (`av.open(..., metadata_errors='ignore')`) which fails on av>=16+.
        """
        try:
            with wave.open(str(audio_path), "rb") as wf:
                if wf.getsampwidth() == 2 and wf.getframerate() == 16000:
                    raw_frames = wf.readframes(wf.getnframes())
                    samples = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
                    channels = wf.getnchannels()
                    if channels > 1:
                        samples = samples.reshape(-1, channels).mean(axis=1)
                    return samples
        except Exception as exc:
            logger.warning(f"Standard WAV load fallback for {audio_path.name}: {exc}")
        return str(audio_path)

    def _get_model(self):
        from faster_whisper import WhisperModel

        size = self.settings.whisper_model_size
        cache_dir = str(self._model_cache_dir())
        key = (size, cache_dir)
        if VideoTranscriptionService._model is None or VideoTranscriptionService._loaded_key != key:
            logger.info(f"Loading offline faster-whisper model='{size}' (int8 CPU) from {cache_dir}")
            VideoTranscriptionService._model = WhisperModel(
                size,
                device="cpu",
                compute_type="int8",
                cpu_threads=2,
                download_root=cache_dir,
            )
            VideoTranscriptionService._loaded_key = key
        return VideoTranscriptionService._model

    def transcribe_video_audio(
        self,
        audio_path: Path,
        language_hint: str = "Punjabi",
    ) -> Dict[str, Any]:
        """
        Transcribe extracted 16kHz WAV audio into timestamped TranscriptSegments.
        Uses automatic spoken-language detection so English, Hindi, and Punjabi videos
        are accurately transcribed even if the UI language dropdown was left on default.
        """
        if not self.settings.enable_local_whisper:
            return {"segments": [], "raw_text": "", "detected_language": None, "reason": "Offline Whisper disabled."}

        if not audio_path or not audio_path.exists() or audio_path.stat().st_size <= 100:
            return {"segments": [], "raw_text": "", "detected_language": None, "reason": "No usable audio file."}

        model = self._get_model()
        audio_input = self._load_pcm16_wav_as_float32(audio_path)
        prompt = (
            "Home cooking recipe steps: wash, chop, peel, grate, heat oil or ghee in a kadai, "
            "roast spices, add salt, turmeric, chilli powder, tomatoes, water, cook, mix and serve."
        )

        # Keep English fixed if selected; auto-detect for Punjabi/Hindi so mixed/accented audio never forces wrong script.
        # task="translate" produces clean English cooking instructions directly in one fast pass (avoids Urdu script output).
        lang_arg = "en" if (language_hint or "").strip().lower() == "english" else None

        raw_chunks: List[Tuple[float, str]] = []
        detected_code = None
        detected_prob = 0.0
        avg_logprobs: List[float] = []

        for use_vad in (True, False):
            segs_iter, info = model.transcribe(
                audio_input,
                beam_size=1,
                best_of=1,
                task="translate",
                language=lang_arg,
                vad_filter=use_vad,
                vad_parameters={"min_silence_duration_ms": 600} if use_vad else None,
                condition_on_previous_text=False,
                initial_prompt=prompt,
            )
            detected_code = getattr(info, "language", None)
            detected_prob = float(getattr(info, "language_probability", 0.0) or 0.0)

            collected: List[Tuple[float, str]] = []
            for seg in segs_iter:
                no_speech = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
                txt = (getattr(seg, "text", "") or "").strip()
                if not txt or no_speech >= 0.90:
                    continue
                collected.append((float(getattr(seg, "start", 0.0) or 0.0), txt))
                avg_logprobs.append(float(getattr(seg, "avg_logprob", -0.5) or -0.5))

            if collected:
                raw_chunks = collected
                break

        if not raw_chunks:
            return {
                "segments": [],
                "raw_text": "",
                "detected_language": detected_code,
                "reason": "No clear spoken instructions were detected in the audio track.",
            }

        sentence_items = _merge_whisper_chunks(raw_chunks)
        resolved_lang = _WHISPER_LANG_CODE_MAP.get(detected_code or "", language_hint)

        from app.agents.recipe_agent import (
            _classify_sentence_action,
            _consolidate_related_sentences,
            _resolve_sentence_translation,
        )

        # Consolidate adjacent Whisper chunks belonging to the same stage while preserving earliest timestamps
        if len(sentence_items) > 1:
            raw_phrases = [p for _, p in sentence_items]
            consolidated_phrases = _consolidate_related_sentences(raw_phrases)
            if consolidated_phrases and len(consolidated_phrases) < len(sentence_items):
                remapped: List[Tuple[float, str]] = []
                src_idx = 0
                for c_phrase in consolidated_phrases:
                    ts_val = sentence_items[min(src_idx, len(sentence_items) - 1)][0]
                    remapped.append((ts_val, c_phrase))
                    # Advance cursor past sentences absorbed into this consolidated stage
                    consumed = 0
                    c_lower = c_phrase.lower()
                    while src_idx < len(sentence_items):
                        frag = sentence_items[src_idx][1].strip().rstrip(".!?।").lower()
                        if frag and frag[:24] in c_lower:
                            src_idx += 1
                            consumed += 1
                        else:
                            break
                    if consumed == 0:
                        src_idx += 1
                sentence_items = remapped

        mean_lp = sum(avg_logprobs) / max(1, len(avg_logprobs))
        conf_level = "high" if mean_lp > -0.65 else ("medium" if mean_lp > -1.1 else "low")

        transcript_segments: List[TranscriptSegment] = []
        for idx, (start_sec, phrase) in enumerate(sentence_items, start=1):
            action_info = _classify_sentence_action(phrase)
            seg = TranscriptSegment(
                id=f"seg_{idx}",
                timestamp=format_timestamp(start_sec),
                seconds=round(start_sec, 2),
                original_phrase=phrase,
                language=resolved_lang,
                english_translation=action_info["cooking_action"],
                interpreted_instruction=action_info["cooking_action"],
                confidence="low" if action_info.get("unclear") else conf_level,
                uncertainty_note=action_info.get("uncertainty_note"),
                edited=False,
            )
            seg.english_translation = _resolve_sentence_translation(seg, action_info)
            transcript_segments.append(seg)

        raw_text = " ".join(s.original_phrase for s in transcript_segments)
        logger.info(
            f"Offline Whisper transcribed {len(transcript_segments)} sentences "
            f"(detected_lang={detected_code}, prob={detected_prob:.2f})"
        )
        return {
            "segments": transcript_segments,
            "raw_text": raw_text,
            "detected_language": detected_code,
            "resolved_language": resolved_lang,
            "language_probability": round(detected_prob, 3),
            "source": "offline_whisper_audio",
        }
