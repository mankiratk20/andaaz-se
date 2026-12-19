"""
Processing job status polling routes for real asynchronous backend tracking.
"""

from __future__ import annotations

from typing import List

from fastapi import APIRouter, HTTPException, status

from app.models.recipe import ProcessingJobStatus
from app.services.processing_service import ProcessingService

router = APIRouter(prefix="/api/processing", tags=["Processing Status"])


@router.get("", response_model=List[ProcessingJobStatus])
async def list_processing_jobs() -> List[ProcessingJobStatus]:
    """List recent video-to-recipe processing jobs."""
    return ProcessingService().list_jobs()


@router.get("/{job_id}", response_model=ProcessingJobStatus)
async def get_processing_status(job_id: str) -> ProcessingJobStatus:
    """Poll real processing stage progress for a video-to-recipe job."""
    job = ProcessingService().get_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found.")
    return job
