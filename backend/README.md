# SENTINEL Backend

## Overview

The `backend/` directory contains the server-side components of SENTINEL. The backend exposes APIs for managing connected LLM providers, ingesting requests, retrieving evaluation results, and coordinating diagnosis and healing workflows.

The backend is built with **Python, FastAPI, and asynchronous request handling**.

## Responsibilities

- Expose REST APIs for the desktop application and SDK.
- Ingest and persist LLM request and response data.
- Manage connected API and model configurations.
- Retrieve dashboard, evaluation, failure, and diagnosis information.
- Coordinate evaluation and healing operations through the AI modules.
- Validate incoming requests and handle errors.
- Integrate with the database layer.

## Architecture

```text
Desktop Application / SDK
          |
          v
      FastAPI App
          |
          v
      API Routes
          |
          +---- Request Ingestion
          +---- API Management
          +---- Evaluations
          +---- Diagnosis
          +---- Healing
          |
          v
   Service / AI Modules
          |
          v
      Database Layer
```

## API Endpoints

Documented project endpoints include:

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/v1/requests/ingest` | Ingest an LLM request or response |
| GET | `/api/v1/apis/` | Retrieve connected APIs |
| GET | `/api/v1/dashboard/global` | Retrieve global dashboard data |
| POST | `/api/v1/healing/trigger` | Trigger a healing operation |
| GET | `/api/v1/evaluations/` | Retrieve evaluation information |

Confirm the actual request schemas and endpoint behavior in the route implementations.

## Running the Backend

From the repository root, activate your Python environment and install the project's declared dependencies.

```bash
python -m uvicorn sentinel.app:app \
  --host 127.0.0.1 \
  --port 8000 \
  --app-dir backend
```

On Windows PowerShell, use the same command on one line if needed.

## Configuration

Configure database connections, provider credentials, and application settings through the project's supported configuration mechanism.

- Keep credentials outside source control.
- Never log raw API keys.
- Validate and sanitize incoming data.
- Use appropriate request timeouts and error handling.

## Testing

Run the backend's available tests using the repository's configured test framework. Verify API responses, input validation, persistence, and error handling.

## Current Status & Code Responsibilities

| Module | Responsibility | Notes |
| :--- | :--- | :--- |
| `sentinel/app.py` | FastAPI application setup, CORS middleware, DB table creation lifespan, unified router mounting | Implemented |
| `sentinel/api/endpoints.py` | Single unified FastAPI controller file hosting all `/api/v1/*` and root REST endpoints (thin handlers delegating to `sentinel/services`) | Implemented |
| `sentinel/api/dependencies.py` | OAuth2 JWT `get_current_developer` & SDK key `verify_sdk_key` dependencies | Implemented |
| `sentinel/core/{config,security,exceptions}.py` | Pydantic `Settings`, JWT/bcrypt auth, Fernet key encryption (`logging.py` empty) | Implemented |
| `sentinel/database/{database,models,seed}.py` | Async SQLAlchemy engine/session (`sqlite+aiosqlite` / `postgresql+asyncpg`), ORM tables, seed script | Implemented |
| `sentinel/schemas/*.py` | Pydantic request/response schemas (`auth`, `api_key`, `connected_api`, `evaluation`, `failure`, `healing`, `model`, `monitoring`, `prediction`, `prompt`) | Implemented |
| `sentinel/services/*.py` | Business logic layer: `auth_service`, `api_connection_service`, `model_service`, `project_service`, `evaluation_service`, `prompt_service`, `pipeline_service`, plus `drift`, `healing`, `alert`, `mlflow`, `dvc`, `provider` services | Implemented (`project_service` chat / some demo helpers retain synthetic defaults) |
| `sentinel/workers/{job_manager,evaluation_worker}.py` | Redis-backed async job queue with in-memory fallback and Ollama evaluation worker | Implemented |

## Related Documentation

- [Root README](../README.md)
- [AI modules](../ai/README.md)
- [Tests](../tests/README.md)
