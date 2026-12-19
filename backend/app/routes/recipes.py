"""
Recipe generation, Family Recipe Library CRUD, Dashboard summary, and Hackathon Demo routes.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, status

from app.models.recipe import (
    DashboardSummary,
    ProcessingJobStatus,
    RecipeDocument,
    RecipeFromTranscriptRequest,
    RecipeGenerateRequest,
    RecipeUpdateRequest,
)
from app.services.ingredient_service import IngredientService
from app.services.processing_service import ProcessingService
from app.services.recipe_service import RecipeService
from app.services.wispr_service import WisprFlowService

router = APIRouter(prefix="/api", tags=["Recipes & Library"])


@router.post("/recipes/generate", response_model=ProcessingJobStatus, status_code=status.HTTP_202_ACCEPTED)
async def generate_recipe_async(
    req: RecipeGenerateRequest,
    background_tasks: BackgroundTasks,
) -> ProcessingJobStatus:
    """
    Launch asynchronous cooking video-to-recipe processing.
    Returns the created job_id immediately so the UI can poll real stages via GET /api/processing/{job_id}.
    """
    processing = ProcessingService()
    job = processing.create_job(req)

    async def _runner() -> None:
        try:
            await processing.run_pipeline(job.job_id, req)
        except Exception:
            # Errors are recorded directly onto job.status='failed' and job.error
            pass

    background_tasks.add_task(_runner)
    return job


@router.post("/recipes/from-transcript", response_model=RecipeDocument, status_code=status.HTTP_201_CREATED)
async def generate_recipe_from_transcript(req: RecipeFromTranscriptRequest) -> RecipeDocument:
    """
    Convert live Wispr Flow dictation or uploaded audio transcript into a structured,
    beginner-friendly family recipe while preserving traditional Punjabi/Hindi expressions
    and marking uncertain ingredient quantities for confirmation.
    """
    return WisprFlowService().convert_transcript_to_recipe(req)


@router.get("/recipes", response_model=List[RecipeDocument])
async def list_recipes(
    search: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    language: Optional[str] = Query(default=None),
) -> List[RecipeDocument]:
    """List saved family recipes with search and filtering."""
    return RecipeService().list_recipes(
        search=search,
        cuisine=cuisine,
        category=category,
        language=language,
    )


@router.get("/recipes/{recipe_id}", response_model=RecipeDocument)
async def get_recipe(recipe_id: str) -> RecipeDocument:
    """Retrieve a full structured recipe document."""
    doc = RecipeService().get_recipe(recipe_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found.")
    return doc


@router.put("/recipes/{recipe_id}", response_model=RecipeDocument)
async def update_recipe(recipe_id: str, patch: RecipeUpdateRequest) -> RecipeDocument:
    """Edit or confirm a saved recipe."""
    updated = RecipeService().update_recipe(recipe_id, patch)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found.")
    return updated


@router.delete("/recipes/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_recipe(recipe_id: str) -> None:
    """Delete a saved recipe from the Family Recipe Library."""
    deleted = RecipeService().delete_recipe(recipe_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found.")


@router.get("/dashboard", response_model=DashboardSummary)
async def get_dashboard_summary() -> DashboardSummary:
    """Return live dashboard counts and recent activity for the Family Recipe Dashboard."""
    recipes = RecipeService().list_recipes()
    jobs = ProcessingService().list_jobs()
    analyses = IngredientService().list_analyses()

    return DashboardSummary(
        total_recipes=len(recipes),
        confirmed_recipes=sum(1 for r in recipes if r.confirmed_by_user),
        demo_recipes=sum(1 for r in recipes if r.is_demo),
        ingredient_analyses_count=len(analyses),
        active_jobs_count=sum(1 for j in jobs if j.status in ("queued", "processing")),
        recent_recipes=recipes[:4],
        recent_jobs=jobs[:5],
        recent_ingredient_analyses=analyses[:4],
    )


@router.post("/demo/gajar-halwa", response_model=RecipeDocument)
async def load_hackathon_demo_recipe() -> RecipeDocument:
    """
    Create/reset and return the clearly labeled Hackathon Demonstration recipe:
    'Dadi's Traditional Punjabi Gajar Ka Halwa'.
    """
    return RecipeService().reset_demo_recipe()
