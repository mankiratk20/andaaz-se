"""
Idempotent local-to-DynamoDB data migration helper for Andaaz Se.

Reads saved recipes (`recipes.json`), ingredient analyses (`ingredient_analyses.json`),
and processing jobs (`processing_jobs.json`) from local storage and migrates them
into Amazon DynamoDB without deleting or overwriting local backup files.

Usage:
    python -m app.services.migration --dry-run
    python -m app.services.migration
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

import boto3

from app.config import get_settings
from app.models.recipe import IngredientAnalysisResponse, ProcessingJobStatus
from app.services.recipe_service import _to_dynamo_safe
from app.utils.logger import get_logger
from app.utils.validators import validate_recipe_json

logger = get_logger(__name__)


def _read_json_list(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception as exc:
        logger.warning(f"Skipping unreadable JSON file {path}: {exc}")
        return []


def migrate_local_to_dynamodb(
    dry_run: bool = False,
    dynamodb_resource: Any = None,
) -> Dict[str, Any]:
    """
    Migrate local recipes, ingredient analyses, and processing jobs into DynamoDB tables.
    Preserves local files untouched so no existing recipe data is lost.
    """
    settings = get_settings()
    db_dir = settings.storage_path / "db"

    recipes = _read_json_list(db_dir / "recipes.json")
    analyses = _read_json_list(db_dir / "ingredient_analyses.json")
    jobs = _read_json_list(db_dir / "processing_jobs.json")

    ddb = dynamodb_resource or boto3.resource("dynamodb", region_name=settings.aws_region)

    summary: Dict[str, Any] = {
        "dry_run": dry_run,
        "region": settings.aws_region,
        "recipes": {"source_count": len(recipes), "migrated": 0, "skipped_invalid": 0},
        "ingredient_analyses": {"source_count": len(analyses), "migrated": 0, "skipped_invalid": 0},
        "processing_jobs": {"source_count": len(jobs), "migrated": 0, "skipped_invalid": 0},
    }

    recipes_table = ddb.Table(settings.dynamodb_recipes_table)
    for raw in recipes:
        try:
            validated = validate_recipe_json(raw).model_dump()
            if not dry_run:
                recipes_table.put_item(Item=_to_dynamo_safe(validated))
            summary["recipes"]["migrated"] += 1
        except Exception as exc:
            logger.warning(f"Skipping invalid recipe during migration: {exc}")
            summary["recipes"]["skipped_invalid"] += 1

    ing_table = ddb.Table(settings.dynamodb_ingredients_table)
    for raw in analyses:
        try:
            validated = IngredientAnalysisResponse.model_validate(raw).model_dump()
            if not dry_run:
                ing_table.put_item(Item=_to_dynamo_safe(validated))
            summary["ingredient_analyses"]["migrated"] += 1
        except Exception as exc:
            logger.warning(f"Skipping invalid ingredient analysis during migration: {exc}")
            summary["ingredient_analyses"]["skipped_invalid"] += 1

    jobs_table = ddb.Table(settings.dynamodb_jobs_table)
    for raw in jobs:
        try:
            validated = ProcessingJobStatus.model_validate(raw).model_dump()
            if not dry_run:
                jobs_table.put_item(Item=_to_dynamo_safe(validated))
            summary["processing_jobs"]["migrated"] += 1
        except Exception as exc:
            logger.warning(f"Skipping invalid job during migration: {exc}")
            summary["processing_jobs"]["skipped_invalid"] += 1

    return summary


def main() -> None:  # pragma: no cover - CLI entrypoint
    parser = argparse.ArgumentParser(description="Migrate local Andaaz Se JSON data to Amazon DynamoDB.")
    parser.add_argument("--dry-run", action="store_true", help="Validate records without writing to DynamoDB.")
    args = parser.parse_args()
    result = migrate_local_to_dynamodb(dry_run=args.dry_run)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":  # pragma: no cover - CLI entrypoint
    main()
