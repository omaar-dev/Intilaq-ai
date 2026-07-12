# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Intilaq.Ai is a Python backend for an AI-powered CV builder and virtual/HR interview platform. There is no frontend in this repo. It consists of one main FastAPI monolith (`backend/`) plus several independently deployable, event-driven microservices under `services/` and `speech_to_text_service/`, all wired together via Redis Streams and orchestrated with `docker-compose.yml`.

There is no README, no automated test suite, and no linter/formatter configuration in this repo — do not assume `pytest`, `black`, `ruff`, etc. are set up; check with the user before introducing tooling.

## Commands

### Running the stack
```bash
docker-compose up --build          # runs mongodb, redis, postgres, speech_to_text_service, fastapi, nginx, notification_service, document_service
```
The main API runs at `https://localhost:8443` (nginx TLS) / `http://localhost:8080` (nginx HTTP), or directly on `:8000` from the `fastapi` container. Swagger UI is served at `/docs`.

### Running the main backend locally (without Docker)
```bash
pip install -r requirements.fastapi.txt
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
```
Requires a populated `.env` at repo root (see `backend/core/config.py` for the full `Settings` schema — Mongo, Postgres, Redis, SMTP, JWT secret, Gemini API key, Whisper service URL, Redis stream/consumer-group names, etc.).

### Running an individual microservice
Each service under `services/<name>/` is a standalone consumer process, started via `python main.py` (see its `Dockerfile.<name>` for the exact build). Each has its own `requirements.<name>.txt` and (for `document_service`) its own `.env`.

### Database migrations (PostgreSQL, via Alembic)
```bash
alembic revision --autogenerate -m "message"
alembic upgrade head
```
`alembic.ini` sets `script_location = migrations` and `prepend_sys_path = .`; the default `sqlalchemy.url` there is a placeholder — real connection info comes from `POSTGRES_URL` in `.env` (see `migrations/env.py`).

## Architecture

### Service topology
- `backend/` — main FastAPI monolith serving all HTTP APIs (auth, CV builder, virtual interviews, HR interview management/review, home dashboard).
- `services/document_service/` — renders/generates CV & interview documents (PDF/DOCX via Playwright, python-docx) triggered by Redis Stream events.
- `services/notification_service/` — sends transactional email (invitations, verification codes) via SMTP + Jinja templates, triggered by Redis Stream events.
- `services/text_answer_evaluation_service/` — evaluates text-based interview answers asynchronously (currently the most skeletal of the three — several dirs are still empty).
- `speech_to_text_service/` — standalone Whisper-based transcription service, called synchronously over HTTP (`WHISPER_SERVICE_URL`) from the main backend rather than via the event bus.

The main backend never calls the three `services/*` microservices synchronously — it publishes events onto Redis Streams via publishers in `backend/data_access/redis/event_publishers/` (`RedisEmailEventPublisher`, `RedisDocumentEventPublisher`, `RedisWhisperEventPublisher`, wired in `backend/core/containers/messaging_container.py`). Each downstream service runs its own `consumer.py` loop (`stream.consume()` → `handler.handle(message)` → `stream.ack()`/`stream.fail()`) and follows a hexagonal-ish layout: `Application/` (handlers, use_cases), `Core/`/`Domain/`, `infra/` (mongo repos, rendering/email adapters, `stream_client.py`, redis cache). Stream names and consumer group names are env-driven (`REDIS_STREAM_DOCUMENT`, `REDIS_CONSUMER_GROUP_DOCUMENT`, etc. in `backend/core/config.py`).

### Dependency injection (main backend)
The main backend uses `dependency-injector` with a container-of-containers composition root:
- `backend/core/containers/application_container.py` (`ApplicationContainer`) composes `InfraContainer`, `RepositoriesContainer`, `AIContainer`, `ServicesContainer`, `MessagingContainer`.
- `backend/core/bootstrap/di_setup.py` (`make_container()`) instantiates `ApplicationContainer`, loads config from `Settings`, and wires each sub-container.
- `backend/core/bootstrap/app_factory.py` (`create_app()`) builds the container, calls `container.wire(modules=[...])` against the *provider* modules (not the routers directly), registers middlewares, and mounts routers.
- FastAPI endpoints don't reach into the container directly — they take `Depends(get_x_service)` where `get_x_service` lives in `backend/core/providers/domain_providers/*` or `backend/core/providers/data_access_providers/*`, which pull from the wired container.

**Note:** this repo is mid-refactor (current branch `feature/mentoring.refactor.1`) from older direct-instantiation patterns to this provider/container pattern — expect some inconsistency between older and newer modules, and check whether a given service already has a corresponding provider before adding one ad hoc.

### API layer
Each `backend/api/<domain>_api/` package holds one `routes_*.py` file per resource/sub-feature plus an `__init__.py` that imports each `router` and exports a flat `all_routers` list; `app_factory.create_app()` iterates over these lists to call `app.include_router(...)`. When adding an endpoint, add the route file (or extend an existing one) and register it in that package's `all_routers`.

Two authentication domains exist side by side and should not be conflated:
- Candidate auth: `backend/api/auth_api/auth/` (`/api/auth/*`, `/api/users/*`)
- HR/recruiter auth: `backend/api/auth_api/auth_hr/` (`/api/hr/*`)

Some route handlers (notably in `backend/api/hr_interview_api/routes_hr_client.py`) are currently commented out — the candidate-side "log into an HR-created interview and submit an answer" flow is mid-refactor and not fully wired up.

### Data layer
- **PostgreSQL** (SQLAlchemy async + Alembic) — relational data; models under `backend/database/models/`, migrations under `migrations/versions/`.
- **MongoDB** (Motor/PyMongo) — documents, CV snapshots, and GridFS-backed file storage (resumes, HR interview video); indexes are set up in `backend/core/bootstrap/mongo_indexes.py` during app lifespan startup.
- **Redis** — caching, OTP/2FA short-lived storage, and the Streams-based event bus described above.

### AI/ML integrations
- Google Gemini (`google-generativeai`) — interview question generation, answer feedback, and scoring (`backend/domain_services/ai_services/gemini_ai_service.py`).
- Whisper (`openai-whisper`) — speech-to-text for interview answers, called via HTTP against `speech_to_text_service` (`whisper_sender_service.py`) and also referenced through a Redis event publisher (`RedisWhisperEventPublisher`) for async transcription jobs.

### Observability
OpenTelemetry instrumentation (`backend/core/instrumentation.py`, `trace_logger.py`) is present across the main backend and each microservice, gated by `enable_tracing`/`jaeger_endpoint` settings. Prometheus/Grafana/Jaeger containers exist in `docker-compose.yml` but are commented out by default.
