# Testing & CI Proposal — Services, Backend Integration, and System-Level Verification

Status: DRAFT for review
Owners: Backend/Platform
Scope: `services/document_service`, `services/notification_service`,
`services/speech_to_text_service`, their integration with `backend/`, project-wide CI,
and system tests (`tests/system/{e2e,event_flows,smoke}` + `loadgen/`).

## 1. Where we are today

**Backend (`backend/` + `tests/`)** already has a real test pyramid and a CI workflow
(`.github/workflows/tests.yml`):
- `tests/unit/**` — service-level unit tests, mocked infra, **blocking** on PRs.
- `tests/integration/**` — real Postgres/Mongo/Redis via docker compose, Alembic
  migrations, **non-blocking** (reporting-only) until proven stable.
- `tests/core/**` — observability/outbox-scheduler metrics tests.

**Services (`services/document_service`, `notification_service`,
`speech_to_text_service`)** are three independent, event-driven workers (Redis
Streams consumer group per service, Mongo-backed idempotency ledger
`processed_events`, a `RetryPolicy`, metrics via OTel). Each has layered
Application/Domain/Infra code but almost no tests:

| Service | Test files | Covers |
|---|---|---|
| document_service | `test_stream_client.py`, `test_idempotency_metrics.py` | stream fail/retry transitions, metrics counters |
| notification_service | `test_stream_client.py` | stream fail/retry transitions only |
| speech_to_text_service | `test_stream_client.py` | stream fail/retry transitions only |

Not covered anywhere: use cases (`GenerateDocumentUseCase`, `ProcessInvitation`,
`SendAuthCode`, the whole transcription workflow with 10+ use cases), handlers
(`DocumentHandler`, `NotificationHandler`, `SpeechHandler`) including routing,
idempotency short-circuiting and retry/DLQ handoff, Mongo/Redis infra adapters, event
mappers, and the renderers/ffmpeg/whisper adapters. There is **no CI job** for any
service — `tests.yml` only runs `tests/unit` and `tests/integration` from the backend
root; `services/*/tests` are never executed by CI today.

**System tests** — `tests/system/e2e`, `tests/system/event_flows`, `tests/system/smoke`
exist as empty directories. `loadgen/traffic_generator.py` + the `Makefile` targets
(`normal`/`errors`/`slow`/`incident`) give an HTTP login-traffic generator against
`fastapi`/`nginx`, but nothing drives the event pipeline (Redis streams →
services → Mongo) or measures it.

**A concrete integration risk found while reviewing this**: `EventEnvelope` is
hand-copied in four places — `backend/core/contracts/events/event_envelope.py` and
once per service — and they have **already drifted**: the backend's envelope has no
`delivery_attempt` field, while all three services' copies do. There is no test or
CI check anywhere that would catch a backend/service contract break. This is the
strongest concrete argument for the contract-testing work in §3.

## 2. Per-service unit test plan

Mirror the backend's existing `tests/unit` layout and conventions (plain
`unittest`/`pytest`, fakes over mocks for infra boundaries, mocked OTel metrics
objects as already done in `test_idempotency_metrics.py`). For each service, add
`services/<service>/tests/` coverage for:

1. **Use cases** (pure logic, fakes for repos/contracts):
   - document_service: `GenerateDocumentUseCase` — snapshot not found, renderer
     failure per stage (html/pdf/docx), repo save failure.
   - notification_service: `ProcessInvitation`, `SendAuthCode` — template context
     building, SMTP sender failure, missing payload fields.
   - speech_to_text_service: each use case in `Application/use_cases/*` in
     isolation (extract/normalize/compress/transcribe/validate/save) plus the
     `transcription_workflow` orchestrator — stage ordering, short-circuit on a
     failed stage, cleanup-on-failure guarantee.
2. **Handlers** (`DocumentHandler`/`NotificationHandler`/`SpeechHandler`): route
   dispatch by `event_name`, unknown-event handling, idempotency short-circuit
   (already-processed key must skip the use case and still ack), retry-policy
   handoff to DLQ after `max_attempts`.
3. **Mappers** (`EventMapper`, `InvitationEventMapper`, `SendCodeEventMapper`):
   malformed/missing payload fields raise a typed error, not a bare `KeyError`.
4. **Infra adapters** with fakes (no real network): `ProcessedEventRepository`
   (mark/is-processed semantics, race on concurrent `mark_processed`), Mongo
   repositories (query shape via a fake Motor collection), `RedisDocumentCache`.
5. **Retry policy** (`Domain/policies/retry_policy.py`): attempt counting,
   DLQ routing boundary — currently untested in all three services.

Target: every `Application/`, `Domain/`, and handler module has at least one test
module; keep infra tests on fakes (real Mongo/Redis belongs in §3, not here) so this
tier stays fast and fully mocked like the backend's `tests/unit`.

## 3. Per-service integration tests (real infra)

New `services/<service>/tests/integration/` (or a shared
`tests/integration/services/` if we want one Mongo/Redis to serve all three —
recommended, since docker-compose already runs one shared Mongo/Redis for local dev)
covering, per service, end-to-end through the actual adapters:

- Publish a real event onto the Redis stream the service consumes → run
  `bootstrap()` + one consumer loop iteration → assert the expected Mongo document
  (generated document / sent notification record / transcript) exists.
- Duplicate delivery of the same `idempotency_key` → use case runs exactly once,
  message is still acked.
- Forced use-case failure → message requeued up to `RetryPolicy.max_attempts`,
  then routed to DLQ (currently `dlq=None` in document_service's bootstrap — needs a
  real DLQ stream/collection before this is testable end-to-end; flag as a
  prerequisite, not just a test gap).
- Consumer-group recovery: kill the consumer mid-message, restart, confirm no
  message loss and no duplicate side effects (pending/XCLAIM behavior).

Wire into CI the same way the backend does it: `continue-on-error: true`
(non-blocking) at first, promoted to blocking once stable — see §4.

## 4. Backend ↔ services integration (contract-level)

This is the layer that's currently the weakest: nothing proves the backend's outbox
producer and the three services' consumers agree on event shape. Proposal:

1. **Single source of truth for `EventEnvelope` and each event payload.** Either
   (a) extract one shared package (`libs/events/`) imported by backend + all three
   services instead of four hand-copies, or — if independent deployability of each
   service must be preserved — (b) keep the per-service copies but add a
   **contract test** in each service plus one in the backend that both deserialize a
   set of golden JSON fixtures (one fixture file per event type/version, checked
   into a shared `tests/contracts/fixtures/` dir) into their own `EventEnvelope`/DTO
   and assert field-for-field equality. Either fixes the `delivery_attempt` drift
   found in §1 and prevents the next one.
2. **Event catalog doc**: one table (event name, version, producer, consumer(s),
   payload schema) in `docs/architecture/`, generated/checked against the fixtures
   above so the doc can't silently go stale.
3. **Outbox → stream integration test** (extends the existing
   `tests/integration/test_outbox_publish_flow.py`): assert the outbox scheduler
   writes a message that a *real* service consumer (not a mock) can successfully
   decode and process — currently that test only checks the backend side of the
   publish, not that any service can read it.
4. **Versioning policy**: decide now (before more event types appear) whether
   payload changes bump `version` and whether consumers must tolerate unknown
   fields (recommended: yes, structural tolerance — additive fields never break
   old consumers).

## 5. CI plan for the whole project

Extend `.github/workflows/tests.yml` (or split into `backend-tests.yml` +
`services-tests.yml` for clearer status checks) with:

```
jobs:
  backend-unit-tests        # existing, blocking
  backend-integration-tests # existing, non-blocking → promote later
  services-unit-tests:      # NEW, blocking, matrix over the 3 services
    strategy:
      matrix:
        service: [document_service, notification_service, speech_to_text_service]
    steps: checkout → setup-python → pip install -r services/${service}/requirements.*.txt
           -r requirements-dev.txt → pytest services/${service}/tests -v
  services-integration-tests: # NEW, non-blocking initially, matrix, real Mongo/Redis
    needs: nothing extra beyond mongodb/redis compose services (no postgres needed)
  contract-tests:            # NEW, blocking — fast, no infra, just fixture decoding
  system-smoke-tests:        # NEW, on a schedule / post-deploy, against a running stack
  docker-build:              # NEW — build all 3 Dockerfiles + fastapi + nginx image on
                              # every PR so a broken Dockerfile/requirements.*.txt
                              # fails CI instead of being discovered at `make up`
```

Other concrete improvements:
- **Path filters** (`on.pull_request.paths`) so a `services/document_service/**`
  change doesn't need to wait on unrelated backend-only jobs, and vice versa —
  keeps PR feedback fast as the matrix grows.
- **Branch protection**: require `backend-unit-tests`, `services-unit-tests`,
  `contract-tests`, and `docker-build` before merge; leave both integration-test
  jobs and smoke/load as reporting-only until each has run green for a few weeks.
- **Promotion rule** (same one already written into `tests.yml`'s comments):
  once an integration suite is stable for N consecutive weeks, flip
  `continue-on-error` to `false`.
- **Load/smoke are not PR-blocking** — they run against a deployed/staging stack on
  a schedule and on `main`, not on every PR (see §6).

## 6. System-level test plan

### 6.1 Smoke (`tests/system/smoke/`)
Minimal, fast, run after every deploy and on a schedule against a live stack
(local `docker compose` stack or staging) through Nginx, not container-internal
ports:
- Health endpoints reachable through `nginx` on 8080/8443 (TLS cert valid).
- One round-trip per surface: login, fetch a CV snapshot, request a document
  generation and poll for completion, submit one interview answer for
  transcription.
- Grafana/Prometheus/Tempo/Loki reachable (observability stack didn't silently
  die) — cheap check since the stack already runs them.
- Runtime budget: under ~2 minutes; failures page/alert immediately.

### 6.2 E2E (`tests/system/e2e/`)
Full user journeys hitting only external surfaces (HTTP via Nginx), asserting on
final state, not internals:
- Account creation → email verification code (notification_service) → login.
- CV build → request resume document (document_service renders
  html→pdf/docx) → download succeeds and the file is a valid PDF/DOCX.
- Interview flow → submit media answer → speech_to_text_service pipeline
  (extract/normalize/transcribe) → transcript appears via the API → score/feedback
  generated.
- Negative paths: invalid media, oversized upload, expired verification code.

### 6.3 Event flows (`tests/system/event_flows/`)
Distinct from e2e: these test the **messaging substrate** directly, not user flows —
closest to what's described in §3/§4 but run against the full composed stack
instead of one service in isolation:
- Publish directly onto a stream, assert the real consumer processes it and the
  side effect lands in the right datastore, with correlation/causation IDs
  propagated end to end (tie into the existing OTel tracing — a flow should show
  as one trace in Tempo spanning backend → Redis → service → Mongo).
- Idempotency under real duplicate delivery (re-XADD the same idempotency_key).
- Consumer-group failover: stop a service container mid-stream, confirm
  `XPENDING` drains correctly once it's back (no stuck/lost messages).
- DLQ path once a real DLQ exists (see §3 prerequisite).
- Backlog drain time: push N events, measure time to zero pending.

### 6.4 Load testing
Two kinds, both belong under `loadgen/` next to the existing
`traffic_generator.py`/Makefile pattern:
- **HTTP load** (extend what exists): add profiles for the document-generation and
  transcription-submission endpoints, not just login, since those are the
  expensive/slow paths (render, ffmpeg, whisper).
- **Event-throughput load** (new): a generator that XADDs events directly at a
  controlled rate/burst and measures consumer-side latency (publish→ack),
  `processed_events` write rate, and queue depth (`XLEN`/`XPENDING`) — feeds the
  Grafana dashboards that already exist for Redis/Mongo exporters, so results are
  visible without new tooling.
- Keep load runs out of PR CI; run them against the local/staging stack on demand
  (`make` targets, same pattern as `normal`/`errors`/`slow`/`incident`) and on a
  schedule, with pass/fail thresholds (p95 latency, error rate, max queue depth)
  recorded so regressions are visible run-over-run.

## 7. Proposed phasing

1. **Phase 1 (1–2 wks)**: per-service unit tests (§2) + wire `services-unit-tests`
   into CI as blocking. Fix the `EventEnvelope` drift found in §1 as part of this
   (cheapest time to fix it is now, before more events are added).
2. **Phase 2**: contract tests (§4) + services integration tests (§3), both
   non-blocking in CI initially.
3. **Phase 3**: system smoke (§6.1) running post-deploy; event-flow tests (§6.3)
   against the composed stack, non-blocking.
4. **Phase 4**: e2e (§6.2) covering the three main user journeys; promote stable
   integration suites to blocking per the existing promotion rule.
5. **Phase 5**: load testing (§6.4) on a schedule with recorded thresholds; real DLQ
   implementation if not already done, unblocking the retry/DLQ tests in §3/§6.3.

## 8. Open decisions for review

- Shared `libs/events/` package vs. per-service copies + contract tests (§4.1) —
  affects how independently each service can be deployed.
- Where service integration tests' Mongo/Redis come from: reuse the one shared
  docker-compose stack (simpler, matches current backend integration tests) vs.
  per-service ephemeral containers (slower, more isolated).
- DLQ implementation is currently absent (`dlq=None`) — needed before retry/DLQ
  tests in §3/§6.3 can be written for real, not just asserted against a stub.
