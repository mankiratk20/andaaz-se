"""
Video metadata, audio extraction, and keyframe extraction service.

Uses system `ffmpeg` if installed, or falls back to the bundled `imageio-ffmpeg` binary.
Extracted frames and audio tracks are stored locally and optionally uploaded to S3.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import get_settings
from app.services.s3_service import StorageService
from app.utils.logger import get_logger

logger = get_logger(__name__)


def format_timestamp(seconds: float) -> str:
    """Format seconds into MM:SS."""
    total = max(0, int(round(seconds)))
    minutes, secs = divmod(total, 60)
    return f"{minutes:02d}:{secs:02d}"


class VideoService:
    """Handles FFmpeg audio extraction and frame sampling from uploaded cooking videos."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.storage = StorageService()

    def _get_ffmpeg_binary(self) -> Optional[str]:
        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg:
            return system_ffmpeg
        try:
            import imageio_ffmpeg

            return imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:
            return None

    def _get_ffprobe_binary(self) -> Optional[str]:
        return shutil.which("ffprobe")

    def probe_duration(self, video_path: Path) -> Optional[float]:
        """Inspect video duration using ffprobe or ffmpeg stderr output."""
        ffprobe = self._get_ffprobe_binary()
        if ffprobe:
            try:
                proc = subprocess.run(
                    [
                        ffprobe,
                        "-v",
                        "quiet",
                        "-print_format",
                        "json",
                        "-show_format",
                        str(video_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if proc.returncode == 0 and proc.stdout:
                    data = json.loads(proc.stdout)
                    dur = data.get("format", {}).get("duration")
                    if dur is not None:
                        return float(dur)
            except Exception as exc:
                logger.warning(f"ffprobe duration check failed: {exc}")

        ffmpeg = self._get_ffmpeg_binary()
        if ffmpeg:
            try:
                proc = subprocess.run(
                    [ffmpeg, "-i", str(video_path)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                for line in (proc.stderr or "").splitlines():
                    if "Duration:" in line:
                        raw = line.split("Duration:")[1].split(",")[0].strip()
                        parts = raw.split(":")
                        if len(parts) == 3:
                            return float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            except Exception:
                pass
        return None

    def extract_audio(self, video_path: Path, job_id: str) -> Dict[str, Any]:
        """
        Extract 16kHz mono WAV audio from a cooking video for optional Wispr Flow SDK transcription.
        Returns metadata even if the video has no audio track or ffmpeg is unavailable.
        """
        ffmpeg = self._get_ffmpeg_binary()
        if not ffmpeg:
            return {
                "extracted": False,
                "reason": "FFmpeg binary unavailable; audio extraction skipped.",
                "local_path": None,
                "s3_key": None,
            }

        audio_filename = f"{job_id}_audio.wav"
        audio_path = self.settings.storage_path / "audio" / audio_filename
        try:
            proc = subprocess.run(
                [
                    ffmpeg,
                    "-y",
                    "-i",
                    str(video_path),
                    "-vn",
                    "-acodec",
                    "pcm_s16le",
                    "-ar",
                    "16000",
                    "-ac",
                    "1",
                    str(audio_path),
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            if proc.returncode == 0 and audio_path.exists() and audio_path.stat().st_size > 100:
                saved = self.storage.save_file_path(
                    local_path=audio_path,
                    folder="audio",
                    filename=audio_filename,
                    content_type="audio/wav",
                )
                return {
                    "extracted": True,
                    "local_path": str(audio_path),
                    "s3_key": saved.get("s3_key"),
                    "media_url": saved.get("media_url"),
                    "size_bytes": audio_path.stat().st_size,
                }
            return {
                "extracted": False,
                "reason": proc.stderr[-300:] if proc.stderr else "No audio stream detected in video.",
                "local_path": None,
                "s3_key": None,
            }
        except Exception as exc:
            logger.warning(f"Audio extraction failed: {exc}")
            return {
                "extracted": False,
                "reason": str(exc),
                "local_path": None,
                "s3_key": None,
            }

    def extract_frames(
        self,
        video_path: Path,
        job_id: str,
        num_frames: int = 6,
    ) -> List[Dict[str, Any]]:
        """
        Extract up to `num_frames` representative cooking frames across the video duration.
        Each frame is saved as a JPEG under `storage/frames/` and uploaded to S3 in AWS mode.
        """
        ffmpeg = self._get_ffmpeg_binary()
        if not ffmpeg or not video_path.exists():
            return []

        duration = self.probe_duration(video_path) or 60.0
        duration = max(duration, 4.0)
        count = max(1, min(num_frames, 10))
        timestamps = [
            round(duration * (i + 0.5) / count, 2) for i in range(count)
        ]

        extracted: List[Dict[str, Any]] = []
        frames_dir = self.settings.storage_path / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        for idx, ts in enumerate(timestamps):
            frame_filename = f"{job_id}_frame_{idx + 1:02d}.jpg"
            frame_path = frames_dir / frame_filename
            try:
                proc = subprocess.run(
                    [
                        ffmpeg,
                        "-y",
                        "-ss",
                        str(ts),
                        "-i",
                        str(video_path),
                        "-frames:v",
                        "1",
                        "-q:v",
                        "3",
                        str(frame_path),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode == 0 and frame_path.exists() and frame_path.stat().st_size > 0:
                    saved = self.storage.save_file_path(
                        local_path=frame_path,
                        folder="frames",
                        filename=frame_filename,
                        content_type="image/jpeg",
                    )
                    extracted.append(
                        {
                            "frame_index": idx,
                            "seconds": ts,
                            "timestamp": format_timestamp(ts),
                            "filename": frame_filename,
                            "local_path": str(frame_path),
                            "s3_key": saved.get("s3_key"),
                            "image_url": saved.get("media_url"),
                        }
                    )
            except Exception as exc:
                logger.warning(f"Failed extracting frame {idx} at {ts}s: {exc}")

        logger.info(f"Extracted {len(extracted)} frames for job {job_id}")
        return extracted
