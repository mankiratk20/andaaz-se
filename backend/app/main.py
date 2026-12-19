"""
Andaaz Se — FastAPI Backend Entrypoint.

"Every Recipe Has a Story."
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_runtime_capabilities, get_settings
from app.routes import ingredients, processing, recipes, transcription, upload
from app.services.recipe_service import RecipeService
from app.services.s3_service import S3Service
from app.utils.logger import get_logger

logger = get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure local storage directories and demo seed recipe exist on startup
    _ = settings.storage_path
    RecipeService()
    caps = get_runtime_capabilities()
    logger.info(
        f"Andaaz Se backend started (configured_mode={caps['configured_mode']}, "
        f"effective_mode={caps['effective_mode']})"
    )
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "AI-powered traditional recipe preservation platform transforming grandmothers' "
        "cooking videos, spoken instructions, and visual techniques into beginner-friendly recipes."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(ingredients.router)
app.include_router(transcription.router)
app.include_router(transcription.transcribe_router)
app.include_router(processing.router)
app.include_router(recipes.router)


@app.get("/api/health", tags=["System"])
async def health_check():
    """Health check and truthful AWS/Local integration status."""
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        **get_runtime_capabilities(),
    }


@app.get("/api/health/s3", tags=["System"])
async def s3_health_check():
    """Dedicated private Amazon S3 bucket connectivity and configuration health check."""
    result = S3Service().check_s3_health()
    if result.get("status") == "error":
        return JSONResponse(status_code=503, content=result)
    return result


@app.get("/api/health/dynamodb", tags=["System"])
async def dynamodb_health_check():
    """Dedicated Amazon DynamoDB recipes table connectivity and configuration health check."""
    result = RecipeService().check_dynamodb_health()
    if result.get("status") == "error":
        return JSONResponse(status_code=503, content=result)
    return result


@app.get("/api/system/status", tags=["System"])
async def system_status():
    """Detailed AWS/Local integration capability matrix."""
    return get_runtime_capabilities()


def _resolve_frontend_dist() -> Path | None:
    """Locate built React frontend assets (`static_frontend/` in container or `frontend/dist/` locally)."""
    candidates = []
    env_dir = os.getenv("FRONTEND_DIST_DIR", "").strip()
    if env_dir:
        candidates.append(Path(env_dir))
    app_parent = Path(__file__).resolve().parent.parent
    candidates.append(app_parent / "static_frontend")
    candidates.append(app_parent.parent / "frontend" / "dist")
    for cand in candidates:
        if (cand / "index.html").is_file():
            return cand.resolve()
    return None


def configure_frontend_static_routes(fastapi_app: FastAPI, dist_dir: Path | None = None) -> None:
    """Mount built React SPA assets and fallback without shadowing `/api/*` endpoints."""
    resolved = dist_dir or _resolve_frontend_dist()
    if not resolved or not (resolved / "index.html").is_file():
        return

    for sub in ("assets", "media"):
        sub_dir = resolved / sub
        if sub_dir.is_dir():
            fastapi_app.mount(f"/{sub}", StaticFiles(directory=str(sub_dir)), name=f"frontend-{sub}")

    @fastapi_app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found.")
        clean_rel = full_path.lstrip("/")
        if clean_rel:
            candidate = (resolved / clean_rel).resolve()
            if resolved in candidate.parents and candidate.is_file():
                return FileResponse(str(candidate))
        return FileResponse(str(resolved / "index.html"))


configure_frontend_static_routes(app)
