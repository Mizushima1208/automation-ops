import datetime as dt
import unittest

from src.fx_review.domain.diary import recorded_in_slot
from src.instagram.domain.publication import publication_counts
from src.note.domain.publication import published_at
from src.stock_review.domain.delivery import receipt_state


class EvidenceRules(unittest.TestCase):
    def test_diary_rejects_pre_slot_record(self):
        now = dt.datetime(2026, 1, 1, 20, tzinfo=dt.timezone.utc)
        doc = dict(schema='fx-daily-evidence-v1', report_date_jst='2026-01-01',
                   checked_at_jst=now.isoformat())
        self.assertEqual(recorded_in_slot(doc, now, now), now)
        self.assertIsNone(recorded_in_slot(doc, now + dt.timedelta(minutes=1), now))

    def test_note_receipt_rejects_account_link_without_matching_article(self):
        now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
        doc = dict(status='published', checkedAt=now.isoformat(),
                   url='https://note.com/sandbox/n/nabc123', noteKey='nabc123')
        self.assertEqual(published_at(doc, now.date(), now), now)
        self.assertIsNone(published_at(dict(doc, noteKey='wrong'), now.date(), now))

    def test_stock_receipt_requires_accepted_recipient_and_slot(self):
        doc = dict(date='2026-01-01', slot='review', state='accepted', accepted=[])
        self.assertEqual(receipt_state(doc, doc['date'], 'review'), 'unknown')
        self.assertIsNone(receipt_state(doc, doc['date'], 'flash'))

    def test_instagram_rejects_markers_embedded_in_messages(self):
        self.assertEqual(publication_counts('echo [post_story] Reels DONE media_id=123'), (0, 0))
        self.assertEqual(publication_counts('[post_story] Reels DONE media_id=123'), (1, 0))
