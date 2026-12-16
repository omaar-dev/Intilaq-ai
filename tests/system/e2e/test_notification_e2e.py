"""
System E2E entry point: notification.email.* flows.

The real assertions (real Redis stream, real NotificationHandler,
real idempotency check against real Mongo, real Jinja template
rendering, mocked SMTP send) live in notification_service's own venv
at services/notification_service/tests/test_notification_e2e.py --
see tests/system/e2e/conftest.py for why this file shells out instead
of importing that code directly.

PRECONDITION: docker compose -f docker-compose.test.yml up -d.
"""
import pytest

pytestmark = [pytest.mark.system_e2e, pytest.mark.integration]


class NotificationSystemE2ETests:
    def test_notification_flows_end_to_end_via_notification_service(
        self, run_service_pytest_fixture,
    ):
        output = run_service_pytest_fixture(
            "notification_service", "tests/test_notification_e2e.py",
        )

        assert "2 passed" in output
        assert "1 xfailed" in output
