import datetime as dt
import unittest

from src.note.application.review_publication import review_publication


class EvidenceStub:
    def health(self, day):
        return {}

    def receipts(self, day):
        return []

    def earlier_receipts(self, day):
        return []

    def has_prepared_article(self, day):
        return True

    def had_processing_error(self, day):
        return False


class NotePublicationReview(unittest.TestCase):
    def test_local_attempt_does_not_prove_publication(self):
        due = dt.datetime(2026, 1, 1, 21, tzinfo=dt.timezone.utc)
        self.assertEqual(review_publication(EvidenceStub(), due, due)[0], '結果不明')

    def test_published_evidence_can_come_from_a_stub_without_browser(self):
        class WithReceipt(EvidenceStub):
            def receipts(self, day):
                return [dict(status='published', checkedAt=due.isoformat(),
                             url='https://note.com/sandbox/n/nabc123', noteKey='nabc123')]

        due = dt.datetime(2026, 1, 1, 21, tzinfo=dt.timezone.utc)
        self.assertEqual(review_publication(WithReceipt(), due, due)[0], '証跡確認')

    def test_receipt_short_circuits_health_and_history_reads(self):
        from unittest.mock import Mock
        due = dt.datetime(2026, 1, 1, 21, tzinfo=dt.timezone.utc)
        evidence = Mock(spec=EvidenceStub)
        evidence.receipts.return_value = [
            dict(status='published', checkedAt=due.isoformat(),
                 url='https://note.com/sandbox/n/nabc123', noteKey='nabc123')
        ]
        self.assertEqual(review_publication(evidence, due, due)[0], '証跡確認')
        evidence.receipts.assert_called_once_with(due.date())
        evidence.health.assert_not_called()
        evidence.earlier_receipts.assert_not_called()

    def test_history_only_read_at_or_after_confirmation_deadline(self):
        from unittest.mock import Mock, call
        due = dt.datetime(2026, 1, 1, 21, tzinfo=dt.timezone.utc)
        evidence = Mock(spec=EvidenceStub)
        evidence.receipts.return_value = []
        evidence.health.return_value = {}
        evidence.has_prepared_article.return_value = False
        evidence.earlier_receipts.return_value = []
        self.assertEqual(review_publication(evidence, due, due + dt.timedelta(minutes=89))[0],
                         '実行結果待ち')
        self.assertEqual(evidence.mock_calls, [
            call.receipts(due.date()), call.health(due.date()), call.has_prepared_article(due.date())
        ])
        self.assertEqual(review_publication(evidence, due, due + dt.timedelta(minutes=90))[0],
                         '証跡なし')
        evidence.earlier_receipts.assert_called_once_with(due.date())
