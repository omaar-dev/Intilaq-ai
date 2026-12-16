"""
System E2E entry point: document.cv_generation.requested.

The real assertions (real Mongo snapshot, real Redis stream, real
DocumentHandler/use case/renderers/GridFS) live in document_service's
own venv at services/document_service/tests/
test_document_generation_e2e.py -- see tests/system/e2e/conftest.py
for why this file shells out instead of importing that code directly.

PRECONDITIONS: docker compose -f docker-compose.test.yml up -d;
document_service's venv set up with playwright chromium + pandoc
available (see that file's own docstring).
"""
import pytest

pytestmark = [pytest.mark.system_e2e, pytest.mark.integration]


class DocumentGenerationSystemE2ETests:
    def test_document_generation_end_to_end_via_document_service(
        self, run_service_pytest_fixture,
    ):
        output = run_service_pytest_fixture(
            "document_service", "tests/test_document_generation_e2e.py",
        )

        assert "1 passed" in output
        assert "1 xfailed" in output
