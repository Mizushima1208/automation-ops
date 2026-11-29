"""Entry point for the complete read-only note publication review flow."""
import datetime as dt

from .ports import PublicationEvidence
import src.note.domain.publication as publication


def review_publication(evidence: PublicationEvidence, due: dt.datetime, now: dt.datetime):
    day = due.date()

    # 1. Check today's publication receipts before reading any other evidence.
    confirmed = publication.review_receipts(evidence.receipts(day), day, now)
    if confirmed is not None:
        return confirmed

    # 2. If no receipt, read this slot's health and any pending attempt.
    state, at = publication.review_health(evidence.health(day), due, now)
    if publication.is_unconfirmed_attempt(state) or evidence.has_prepared_article(day):
        return publication.unconfirmed_attempt(at, evidence.had_processing_error(day))

    # 3. Report a known outcome or wait until the confirmation window expires.
    current = publication.review_without_receipt(state, at, due, now)
    if current is not None:
        return current

    # 4. Only after the window expires, look for the last confirmed publication.
    return publication.review_history(evidence.earlier_receipts(day), now)
