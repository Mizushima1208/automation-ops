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
