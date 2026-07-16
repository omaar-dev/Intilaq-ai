# CLAUDE.md

This file provides guidance to Claude Code when working with this repository.

---

# Project Overview

Intilaq.AI is a Python backend for an AI-powered CV Builder and Virtual/HR Interview platform.

This repository contains:

- A FastAPI backend (`backend/`)
- Multiple event-driven microservices (`services/`)
- A standalone Speech-to-Text service (`speech_to_text_service/`)

There is no frontend in this repository.

The system follows a layered architecture with Dependency Injection, DTO-based domain models, Repository Pattern, and Event-Driven communication using Redis Streams.

---

# Build & Development

## Start all services

```bash
docker compose up -d
```

## View logs

```bash
docker compose logs -f
```

## Stop all services

```bash
docker compose down
```

## Rebuild containers

```bash
docker compose up --build -d
```

---

# Running FastAPI without Docker

```bash
pip install -r requirements.fastapi.txt

uvicorn backend.main:app \
    --reload \
    --host 0.0.0.0 \
    --port 8000
```

Requires a valid `.env`.

---

# Database Migration

```bash
alembic revision --autogenerate -m "message"

alembic upgrade head
```

---

# Architecture

The project follows:

- Layered Architecture
- Dependency Injection
- DTO-first Design
- Repository Pattern
- Event-Driven Processing

High-level architecture:

```
API
↓

Domain Services
↓

Repositories
↓

MongoDB / PostgreSQL / Redis / GridFS
```

---

# Dependency Injection

Dependency Injection is implemented using `dependency-injector`.

Composition Root:

```
ApplicationContainer
    ├── InfraContainer
    ├── RepositoriesContainer
    ├── AIContainer
    ├── ServicesContainer
    └── MessagingContainer
```

The application is bootstrapped through:

```
backend/core/bootstrap/
```

Never instantiate services or repositories manually.

Always use Providers.

---

# Repository Rules

Repositories are responsible for:

- Database access
- MongoDB queries
- SQL queries
- GridFS access
- DTO mapping
- MongoDB indexes

Repositories must NOT contain business logic.

Repositories should return DTOs whenever possible.

Business services should never manipulate raw MongoDB documents directly.

---

# DTO Rules

The project uses DTOs extensively.

Repositories:

```
MongoDB Document
↓

DTO
```

Services:

```
DTO

↓

Business Logic

↓

DTO
```

Only repositories should convert between documents and DTOs.

---

# Interview Architecture

Interview data is stored inside a single Interview Session document.

```
InterviewSession

├── Questions[]

│     ├── Workflow
│     ├── Answer
│     └── Evaluation

├── User

├── Job

└── Session Metadata
```

Answers are embedded inside each question.

Evaluations are embedded inside each question.

Workflow is embedded inside each question.

InterviewSession is the source of truth.

Avoid creating duplicate interview state across collections.

---

# Workflow

Each interview question owns an independent workflow.

Current stages:

```
Generation

↓

Upload

↓

Transcription

↓

Evaluation

↓

Completed
```

Each stage tracks its own status.

Services update DTO workflow state before persistence.

Repositories persist the updated DTO.

Avoid scattered partial Mongo updates.

---

# Event-Driven Processing

Long-running operations should be asynchronous.

Examples:

- Whisper Transcription
- AI Evaluation
- Notifications
- Document Generation

Services should publish events.

Consumers perform background processing.

Avoid blocking HTTP requests with expensive operations.

---

# GridFS

Interview media is stored in GridFS.

Metadata is stored inside:

```
fs.files.metadata
```

Repositories own GridFS metadata updates.

Services should not update GridFS collections directly.

---

# MongoDB Indexes

Every MongoDB repository should expose:

```python
create_indexes()
```

Indexes are created during application startup through:

```
backend/core/bootstrap/mongo_indexes.py
```

Repositories own their indexes.

---

# API Layer

Each API package exports:

```
all_routers
```

The application factory automatically includes all routers.

When adding endpoints:

- Add or update the appropriate route module.
- Register it inside that package's `all_routers`.

---

# PostgreSQL

Used for:

- Authentication
- CV relational data
- HR relational data

Managed through:

- SQLAlchemy Async
- Alembic

---

# MongoDB

Used for:

- Interview Sessions
- CV Snapshots
- Dashboard data
- GridFS metadata

Motor is used for async access.

---

# Redis

Used for:

- OTP
- Session cache
- Redis Streams
- Temporary state

---

# AI Services

Google Gemini is responsible for:

- Question generation
- Best answer generation
- Feedback generation
- Similarity scoring

Whisper is responsible for:

- Speech-to-text transcription

---

# Business Rules

Services coordinate workflows.

Repositories perform persistence.

DTOs carry state.

Providers resolve dependencies.

Containers compose the application.

---

# Coding Rules

Prefer:

- Small methods
- Single Responsibility
- DTO-first programming
- Repository Pattern
- Dependency Injection

Avoid:

- Raw MongoDB manipulation inside services
- Manual dependency creation
- Business logic inside repositories
- Duplicating state across collections

---

# Notes

This repository is under active refactoring.

Prefer the newer architecture over legacy implementations whenever both exist.

Follow the established patterns instead of introducing new architectural styles.