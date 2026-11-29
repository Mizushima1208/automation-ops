"""Decide what a scheduled note publication review can establish."""
import datetime as dt

from .ports import PublicationEvidence
from ..domain.publication import parse_timestamp, published_at

PREPARED = {
    'publication_unknown', 'prepared_requires_review', 'prepared_no_publish',
    'published_verified',
}
FAILED = {
    'preflight_failed', 'network_unavailable', 'strategy_source_unavailable',
    'text_generation_failed', 'image_generation_failed', 'manifest_preflight_failed',
}


def review_publication(evidence: PublicationEvidence, due: dt.datetime, now: dt.datetime):
    day = due.date()
    health = evidence.health(day)
    state = health.get('state') if health.get('date') == day.isoformat() and health.get('schema') == 'note-daily-health-v1' else None
    at = parse_timestamp(health.get('at'), now)
    if not isinstance(state, str) or not at or not due <= at <= now:
        state = None
    dates = [stamp for receipt in evidence.receipts(day) if (stamp := published_at(receipt, day, now))]
    if len(dates) > 1:
        return '二重起動', '同じ日付に複数の公開確認記録', max(dates)
    if dates:
        return '証跡確認', 'ローカルに公開確認receiptあり。現在の公開状態は照会していない', dates[0]
    if state in PREPARED or evidence.has_prepared_article(day):
        suffix = '。処理の非0終了記録あり' if evidence.had_processing_error(day) else ''
        return '結果不明', '公開確認receiptがない。自動再投稿しない' + suffix, at
    if state in {'skipped_editorial', 'skipped_insufficient_evidence'}:
        return '安全見送り', '根拠または題材不足による見送り。未公開', at
    if state == 'skipped_title_unverified':
        return '結果不明', '記事一覧または重複照合が確認できない', at
    if state in FAILED:
        return '失敗', '当該枠で準備/生成処理の失敗記録。公開成功ではない', at
    if now < due + dt.timedelta(minutes=90):
        return '実行結果待ち', '予定枠の確認猶予内', due
    for earlier_day, receipt in evidence.earlier_receipts(day):
        stamp = published_at(receipt, earlier_day, now)
        if stamp:
            return '期限超過', '当該枠の証跡なし。最終公開確認receiptは過去枠', stamp
    return '証跡なし', '当該枠の公開確認・見送り記録なし', None
