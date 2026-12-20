# Build from repository root: docker build -f backend/Dockerfile -t andaaz-se-backend .

FROM node:20-alpine AS frontend-builder
WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# Same-origin API calls through FastAPI behind the ALB
ENV VITE_API_BASE_URL=""
RUN npm run build


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    LOCAL_STORAGE_DIR=/tmp/andaaz-se-storage \
    WHISPER_MODEL_DIR=/app/whisper_models

WORKDIR /app

# Install FFmpeg for cooking video frame/audio extraction and curl for container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./requirements.txt
# System ffmpeg is already installed above, so skip the ~78 MB imageio-ffmpeg wheel inside Linux containers
RUN grep -vi '^imageio-ffmpeg' requirements.txt > /tmp/requirements-docker.txt \
    && pip install --no-cache-dir -r /tmp/requirements-docker.txt \
    && rm -f /tmp/requirements-docker.txt \
    && mkdir -p /app/whisper_models \
    && python -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8', download_root='/app/whisper_models')"

COPY backend/app ./app
COPY --from=frontend-builder /frontend/dist ./static_frontend

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /tmp/andaaz-se-storage \
    && chown -R appuser:appuser /app /tmp/andaaz-se-storage

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl --fail http://127.0.0.1:8000/api/health || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
