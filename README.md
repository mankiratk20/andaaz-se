# Andaaz Se — AI-Powered Traditional Recipe Preservation Platform

> **"Every Recipe Has a Story."**  
> *"Technology can preserve what generations have taught us by hand."*

**Andaaz Se** transforms grandmothers' cooking videos, spoken instructions, gestures, and intuitive expressions into structured, beginner-friendly family recipes—without erasing cultural wisdom or inventing fake measurements.

---

## 1. Problem Statement

Traditional Indian family recipes are rarely recorded in standardized grams or millilitres. Instead, they live inside lived demonstrations and informal phrases such as:

- *"Thoda jeha dudh pa deo"* (Add a little milk)
- *"Carrots nu changi tarah bhun lo"* (Roast the carrots thoroughly)
- *"Jadon tak rang badal na jaave"* (Until the colour changes)
- *"Andaze se daal do"* (Add according to intuition)
- *"Ek mutthi bhar badam"* (A handful of almonds)

Translating these phrases into generic English or guessing arbitrary weights destroys the cook's real craft. Beginners need **visual cues**, **preserved original expressions**, **cooking-stage alignment**, and **honest uncertainty confirmation**.

---

## 2. Proposed Solution & Unique Features

1. **AI Cooking Video-to-Recipe Generator (`Create Your Family Recipe`)**
   - Upload a video in **Punjabi**, **Hindi**, or **English**, preview it, and launch asynchronous backend processing.
   - Tracks real backend stages: `Video uploaded` → `Speech transcription` → `Ingredient recognition` → `Cooking-stage analysis` → `AI recipe generation` → `Recipe ready`.
2. **AI Ingredient Recognition (`Identify Ingredients`)**
   - Upload an ingredient image, capture a cooking photo, or extract a keyframe from a cooking video.
   - Uses Amazon Bedrock multimodal vision to detect Indian & regional ingredients (e.g., *Gajar*, *Desi Ghee*, *Dudh*, *Cheeni*, *Badam*, *Chhoti Elaichi*), form (`raw` / `cooked` / `uncertain`), confidence level, and visual description.
   - **Honesty Guardrail:** Never guesses exact weights from a photo (`Needs confirmation`) and labels low-confidence items `"Uncertain — please confirm"`.
   - Full interactive confirmation: confirm, edit names, change quantities/units, remove false detections, add missing ingredients, and carry them straight into recipe generation.
3. **Speech-to-Recipe Intelligence (Wispr Flow)**
   - **Live Voice Dictation (Windows):** Users dictate directly into Recipe Name, Ingredients, Cooking Instructions, and Family Cooking Tips in Punjabi, Hindi, or English—Wispr Flow types into the focused input field with zero fake microphone simulation.
   - **Uploaded Audio Transcription (Optional `wisprflow-sdk`):** Supports uploading audio recordings (`.m4a`, `.mp3`, `.wav`) to private Amazon S3 (`andaaz-se-media-2026-5421`, `eu-north-1`) and optionally transcribing them via the community-maintained `wisprflow-sdk` adapter when manually installed and enabled (`ENABLE_WISPR_FLOW_SDK=true`). If unavailable or unauthenticated, the uploaded recording is retained for retry and no fake transcript is generated.
4. **Visual Cooking Stage Recognition**
   - Extracts video keyframes via FFmpeg and aligns them with transcript timestamps in a `Timestamp | Spoken instruction | Visual observation | Cooking stage` timeline.
5. **Strands AI Recipe Agent & Traditional Cooking Wisdom (`Dadi's Secret`)**
   - Orchestrated via **Strands Agents SDK** (`backend/app/agents/recipe_agent.py`) + **Amazon Bedrock**.
   - Every generated recipe includes a dedicated **Dadi's Secret — Traditional Cooking Wisdom** section with original expression, simple translation, what the cook means, visual cooking cue, and quantity certainty (`Confirmed` / `Estimated` / `Unknown`).
   - Validates structured JSON (`validate_recipe_json`) before persistence.
6. **Beginner Mode & Family Recipe Library**
   - Toggleable **Beginner Mode** showing step-by-step instructions, ingredient used, cooking stage, visual reference, grandmother's phrase, beginner cooking tip, and duration (only when supported by the recording).
   - Searchable, filterable Family Recipe Library backed by **Amazon DynamoDB** (AWS mode) or local JSON persistence (Local mode), with edit, delete, and **PDF export**.

---

## 3. AWS Production Architecture (Single-Origin ALB + ECS Fargate, No CloudFront / No Bedrock)

```
+-------------------------------------------------------------------+
|      Internet-Facing Application Load Balancer (Port 80 -> 8000)   |
+---------------------------------+---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|     ECS Fargate Container (backend/Dockerfile: Node build + Py3.12)|
|  /* -> React SPA (`static_frontend/index.html`, `/assets`, `/media`)|
|  /api/* -> FastAPI REST API + FFmpeg (`/api/health`, `/api/recipes`)|
+----+-------------------------------+----------------------+-------+
     |                               |                      |
     v                               v                      v
+-------------------+     +---------------------+   +---------------+
| Amazon S3         |     | Amazon DynamoDB     |   | CloudWatch    |
| andaaz-se-media-  |     | - andaaz_se_recipes |   | Logs          |
| 2026-5421 (Priv.) |     | - ..._processing_   |   | /aws/andaaz-  |
| Videos, Audio,    |     |   jobs              |   | se/backend    |
| FFmpeg Frames     |     | - ..._ingredient_   |   +---------------+
+-------------------+     |   analyses          |
                          +---------------------+
```

### Services & Integrations Used
1. **Amazon S3**: Private AES-256 encrypted bucket (`andaaz-se-media-2026-5421`, `eu-north-1`) for recipe audio, cooking videos, ingredient photos, and FFmpeg-extracted frames via short-lived presigned URLs (`900s`).
2. **Amazon DynamoDB**: Persistent NoSQL storage (`andaaz_se_recipes`, `andaaz_se_processing_jobs`, `andaaz_se_ingredient_analyses`) with paginated scans, CRUD, and local-to-DynamoDB migration (`python -m app.services.migration`).
3. **Amazon ECR & ECS Fargate**: Single containerized React + FastAPI + FFmpeg service built from `backend/Dockerfile` with least-privilege ECS IAM Task & Execution roles (`infra/ecs-stack.yaml`).
4. **Application Load Balancer**: Internet-facing public entry point serving both the React frontend and `/api/*` endpoints from one origin.
5. **Amazon CloudWatch**: Structured JSON logging and error monitoring (`/aws/andaaz-se/backend`).
6. **Wispr Flow (Live Dictation + Optional `wisprflow-sdk`)**: Windows OS-focused live dictation into recipe fields (Punjabi, Hindi, English), plus an optional Python adapter for uploaded audio files.
7. **Deterministic Recipe Orchestrator (`backend/app/agents/recipe_agent.py`)**: Synthesizes chronological cooking steps and *Dadi's Secret* traditional expressions without Amazon Bedrock or paid LLM APIs.

---

## 4. Operating Modes: Local Mode vs AWS Mode

Andaaz Se never silently pretends sample data came from AWS.

| Mode | Configuration | Behavior |
| --- | --- | --- |
| **LOCAL MODE** | `APP_MODE=local` (default) | Local disk storage (`backend/storage/`), Windows Wispr Flow live dictation, FFmpeg frame extraction, optional private S3 (`ENABLE_S3=true`) when AWS CLI credentials exist, and clearly labeled `[Sample / Local Demo]` outputs for Bedrock/demo scenes. |
| **AWS MODE** | `APP_MODE=aws` + IAM role or `AWS_PROFILE` | Live private S3 uploads, Amazon Bedrock multimodal inference, Strands Agent Bedrock orchestration, DynamoDB persistence, and CloudWatch logging. |

### Unofficial `wisprflow-sdk` Dependency & Limitations

Uploaded audio transcription uses the **unofficial, community-maintained** PyPI package `wisprflow-sdk` (`>=0.1.3`), which is **disabled by default** (`ENABLE_WISPR_FLOW_SDK=false`) and commented out in `backend/requirements.txt`:

- **Not Official / Reverse-Engineered**: `wisprflow-sdk` is maintained by the community (`ThisisShashwat/wisprflow-sdk`) and is not an official Wispr Flow developer API; future updates to the Wispr Flow desktop application can break compatibility.
- **Requirements**: Python `>=3.9`, `ffmpeg` available on `PATH` (for audio formats like `.m4a`), and an active, signed-in **Wispr Flow desktop application** session on Windows (`%APPDATA%\Wispr Flow\session.json` and `%LOCALAPPDATA%\WisprFlow\wispr_runtime.json`).
- **No Auto-Patching**: Andaaz Se **never** runs `wisprflow-patch` or modifies your installed Wispr Flow application automatically.
- **Zero Fake Transcripts**: If `wisprflow-sdk` is not installed, `ENABLE_WISPR_FLOW_SDK=false`, or desktop authentication fails/expires, `POST /api/transcribe/{asset_id}` returns a clear `503` error and retains the uploaded recording (`recording_retained: true`) so you can retry or use Live Voice Dictation directly.

Check live integration status anytime at `GET /api/health` or on the **How It Works** page in the UI.

---

## 5. Local Setup & Running Instructions

### Prerequisites
- Python 3.11+
- Node.js 18+ and npm
- Optional: system `ffmpeg` (if absent, `imageio-ffmpeg` provides a bundled binary automatically)

### 1. Backend Setup (FastAPI)

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # or: cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Interactive API docs will be available at:
- Swagger UI: `http://localhost:8000/docs`
- Health Check: `http://localhost:8000/api/health`

### 2. Frontend Setup (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests directly to `http://localhost:8000`.

---

## 6. AWS Setup & Production Deployment Instructions (`eu-north-1`)

1. **Ensure IAM Deployment Permissions**: Attach the least-privilege policy from `infra/iam-deployer-policy.json` (or equivalent admin role) to your deployment user/role so CloudFormation, ECR, ECS Fargate, DynamoDB, CloudWatch, IAM role creation, S3, and CloudFront can be provisioned.
2. **Build & Push Combined React + FastAPI Docker Image to ECR**:
   ```bash
   aws ecr get-login-password --region eu-north-1 | docker login --username AWS --password-stdin 496226944831.dkr.ecr.eu-north-1.amazonaws.com
   docker build -f backend/Dockerfile -t andaaz-se-backend .
   docker tag andaaz-se-backend:latest 496226944831.dkr.ecr.eu-north-1.amazonaws.com/andaaz-se-backend:latest
   docker push 496226944831.dkr.ecr.eu-north-1.amazonaws.com/andaaz-se-backend:latest
   ```
3. **Deploy CloudFront-Free Stack (`infra/ecs-stack.yaml`)**:
   ```bash
   aws cloudformation deploy \
     --region eu-north-1 \
     --stack-name andaaz-se-production \
     --template-file infra/ecs-stack.yaml \
     --parameter-overrides file://infra/stack-parameters.json \
     --capabilities CAPABILITY_NAMED_IAM
   ```
4. **Migrate Existing Local Recipes to DynamoDB (Preserves Local JSON Files)**:
   ```bash
   cd backend
   python -m app.services.migration --dry-run
   python -m app.services.migration
   ```
5. **Verify Live ALB Endpoints**:
   - `GET http://<ALB-DNS>/` (React SPA)
   - `GET http://<ALB-DNS>/api/health`
   - `GET http://<ALB-DNS>/api/health/s3`
   - `GET http://<ALB-DNS>/api/health/dynamodb`

---

## 7. API Documentation

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check + live AWS/Local/Wispr capability status |
| `GET` | `/api/health/s3` | Private Amazon S3 bucket connectivity check |
| `GET` | `/api/system/status` | Detailed service status matrix |
| `POST` | `/api/upload` | Upload cooking video, audio, or ingredient image |
| `POST` | `/api/upload/recipe-media` | Upload recipe audio/image privately to S3 (`andaaz-se-media-2026-5421`) & persist metadata |
| `POST` | `/api/upload/presign` | Generate short-lived S3 presigned PUT URL (S3 enabled) |
| `GET` | `/api/transcribe/status` | Inspect Wispr Flow live dictation & optional SDK status |
| `POST` | `/api/transcribe/{asset_id}` | Transcribe uploaded audio via optional `wisprflow-sdk` (retains recording on error) |
| `GET` | `/api/transcribe/{asset_id}` | Get transcription status/result for an uploaded audio asset |
| `POST` | `/api/ingredients/analyze` | Analyze image, video frame, or sample tray |
| `PUT` | `/api/ingredients/{analysis_id}` | Save confirmed/edited/added ingredients |
| `POST` | `/api/recipes/from-transcript` | Convert live Wispr Flow dictation or audio transcript into a structured recipe |
| `POST` | `/api/recipes/generate` | Start async video-to-recipe job (`202 Accepted`) |
| `GET` | `/api/processing/{job_id}` | Poll real stage-by-stage processing status |
| `GET` | `/api/recipes` | List, search, and filter saved family recipes |
| `GET` | `/api/recipes/{recipe_id}` | Get full recipe (Beginner Mode + Dadi's Secret + Timeline) |
| `PUT` | `/api/recipes/{recipe_id}` | Update or confirm saved recipe |
| `DELETE` | `/api/recipes/{recipe_id}` | Delete recipe |
| `PUT` | `/api/transcription/{recipe_id}` | Edit and save transcript segments |
| `GET` | `/api/dashboard` | Live dashboard metrics and recent activity |
| `POST` | `/api/demo/gajar-halwa` | Reset/load the Hackathon Demo recipe |

---

## 8. Hackathon Demonstration Guide ("Dadi's Gajar Ka Halwa")

1. Open **Home** (`http://localhost:5173`) to view the warm cultural interface and live Recipe Dashboard.
2. Click **Identify Ingredients**, upload a tray image (or click **Load Sample Indian Tray**), inspect regional names, confidence badges, and `"Uncertain — please confirm"` flags. Confirm carrots/almonds, add a missing ingredient, click **Save Confirmed List**, and click **Use in Create Recipe**.
3. On **Create Your Family Recipe**, upload a Punjabi cooking video (or click **Run Hackathon Demo (Gajar Ka Halwa)**).
4. Watch the 6 real backend stages execute: `Video uploaded` → `Speech transcription` → `Ingredient recognition` → `Cooking-stage analysis` → `AI recipe generation` → `Recipe ready`.
5. Review **Dadi's Secret — Traditional Cooking Wisdom** (showing *"Thoda jeha dudh pa deo"* and *"Carrots nu changi tarah bhun lo"* preserved with visual cues and no invented gram weights).
6. Toggle **Beginner Mode**, edit a transcript line inline, explore the **Visual Cooking Stage Timeline**, and click **Download PDF** or browse the **Recipe Library**.

---

## 9. Testing Instructions

### Backend Tests (`pytest`)
```bash
cd backend
pytest -v
```

### Frontend Production Build Check
```bash
cd frontend
npm run build
```

---

## 10. Limitations & Future Scope

- **Local Fallback Transparency**: In `APP_MODE=local`, speech transcription and multimodal vision return clearly labeled sample/heuristic results unless `APP_MODE=aws` is configured with active AWS credentials and Bedrock model access.
- **Future Enhancements**: Multi-speaker family voice diarization, Cognito family member login & sharing, automated multi-angle gesture tracking, and printable heirloom family cookbooks.
