
.PHONY: up down build logs restart \
        test-up test-down test-logs \
        test-unit test-integration test-system-e2e test-all \
        normal errors slow incident

PYTHON := ./.venv/bin/python

RATE ?= 2
DURATION ?= 60
BASE_URL ?= https://omars-macbook-air.tail702803.ts.net:8443

up:
	docker compose up -d

down:
	docker compose down

build:
	docker compose build

logs:
	docker compose logs -f

restart:
	docker compose restart

# Dedicated, isolated TEST database stack (docker-compose.test.yml):
# separate ports (27018/5433/6380), separate volumes, throwaway
# credentials in .env.test -- never touches the dev stack's data, so
# it can't drift from an older .env like the dev stack's volumes can.
test-up:
	docker compose -f docker-compose.test.yml up -d

test-down:
	docker compose -f docker-compose.test.yml down

test-logs:
	docker compose -f docker-compose.test.yml logs -f

# Test suites. test-integration/test-system-e2e both require the
# dedicated test stack running first (`make test-up`).
test-unit:
	$(PYTHON) -m pytest tests/unit -v

test-integration:
	$(PYTHON) -m pytest tests/integration -v

# System E2E: shells into each microservice's OWN venv (see
# tests/system/e2e/conftest.py) -- requires every services/<name>/
# .venv to exist already (see each service's requirements-dev.txt),
# plus playwright chromium + pandoc + ffmpeg for the services that
# need them.
test-system-e2e:
	$(PYTHON) -m pytest tests/system/e2e -v

test-all: test-unit test-integration test-system-e2e

# Login Traffic Generator

normal:
	$(PYTHON) loadgen/traffic_generator.py normal \
		--base-url $(BASE_URL) --rate $(RATE) --duration $(DURATION)

errors:
	$(PYTHON) loadgen/traffic_generator.py errors \
		--base-url $(BASE_URL) --rate $(RATE) --duration $(DURATION)

slow:
	$(PYTHON) loadgen/traffic_generator.py slow \
		--base-url $(BASE_URL) --rate $(RATE) --duration $(DURATION)

incident:
	$(PYTHON) loadgen/traffic_generator.py incident \
		--base-url $(BASE_URL) --rate $(RATE) --duration $(DURATION)







