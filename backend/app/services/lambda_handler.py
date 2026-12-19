"""
AWS Lambda Asynchronous Video Processing Handler for Andaaz Se.

Designed to be triggered by:
- Amazon S3 `ObjectCreated` events (when a cooking video lands in the private S3 bucket)
- Amazon API Gateway / SQS invocation with a RecipeGenerateRequest payload
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict

from app.models.recipe import RecipeGenerateRequest
from app.services.processing_service import ProcessingService
from app.utils.logger import get_logger

logger = get_logger(__name__)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:  # pragma: no cover - AWS runtime entrypoint
    """AWS Lambda entrypoint for asynchronous recipe processing."""
    logger.info(f"Lambda received event: {json.dumps(event)[:500]}")
    service = ProcessingService()

    # Handle S3 PutObject notification
    if "Records" in event and event["Records"]:
        record = event["Records"][0]
        if "s3" in record:
            s3_key = record["s3"]["object"]["key"]
            filename = s3_key.split("/")[-1]
            req = RecipeGenerateRequest(
                recipe_name=f"Family Recipe ({filename})",
                language="Punjabi",
                video_filename=filename,
                s3_key=s3_key,
            )
            job = service.create_job(req)
            recipe = asyncio.run(service.run_pipeline(job.job_id, req))
            return {
                "statusCode": 200,
                "body": json.dumps(
                    {"job_id": job.job_id, "recipe_id": recipe.recipe_id, "status": "completed"}
                ),
            }

    # Handle direct API Gateway / JSON invocation
    body = event.get("body", event)
    if isinstance(body, str):
        body = json.loads(body)

    req = RecipeGenerateRequest.model_validate(body)
    job = service.create_job(req)
    recipe = asyncio.run(service.run_pipeline(job.job_id, req))
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(
            {"job_id": job.job_id, "recipe_id": recipe.recipe_id, "status": "completed"}
        ),
    }
