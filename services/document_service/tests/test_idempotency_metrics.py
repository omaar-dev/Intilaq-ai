import unittest
from unittest.mock import Mock

from observability import metrics


class IdempotencyMetricsTests(unittest.TestCase):
    def setUp(self):
        metrics._idempotency_checks = Mock()
        metrics._idempotency_duplicates = Mock()
        metrics._idempotency_conflicts = Mock()

    def test_hit_records_check_and_duplicate(self):
        metrics.record_idempotency_check("processed_events", "hit")

        metrics._idempotency_checks.add.assert_called_once()
        metrics._idempotency_duplicates.add.assert_called_once()
        metrics._idempotency_conflicts.add.assert_not_called()

    def test_conflict_records_check_and_conflict(self):
        metrics.record_idempotency_check("processed_events", "conflict")

        metrics._idempotency_checks.add.assert_called_once()
        metrics._idempotency_duplicates.add.assert_not_called()
        metrics._idempotency_conflicts.add.assert_called_once()

    def test_workflow_records_started_and_completed_with_duration(self):
        metrics._workflow_started = Mock()
        metrics._workflow_completed = Mock()
        metrics._workflow_failed = Mock()
        metrics._workflow_duration = Mock()

        metrics.record_workflow_started("document_generation")
        metrics.record_workflow_result("document_generation", "completed", 12.5)

        metrics._workflow_started.add.assert_called_once()
        metrics._workflow_completed.add.assert_called_once()
        metrics._workflow_failed.add.assert_not_called()
        metrics._workflow_duration.record.assert_called_once()

    def test_domain_failure_records_bounded_classification(self):
        metrics._domain_failures = Mock()

        metrics.record_domain_failure("document_generation", "document_processing")

        metrics._domain_failures.add.assert_called_once()
        attributes = metrics._domain_failures.add.call_args.args[1]
        self.assertEqual(attributes["operation"], "document_generation")
        self.assertEqual(attributes["failure_type"], "document_processing")


if __name__ == "__main__":
    unittest.main()
