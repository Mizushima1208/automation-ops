"""Public note receipt contract. No account or network access."""
import datetime as dt
import re
from urllib.parse import urlsplit

def parse_timestamp(value, now):
    if not isinstance(value, str):
        return None
    try:
        at = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return at.astimezone(now.tzinfo) if at.tzinfo else at.replace(tzinfo=now.tzinfo)
    except (ValueError, OverflowError):
        return None


def published_at(data, day, now):
    if data.get('status') != 'published':
        return None
    at = parse_timestamp(data.get('checkedAt'), now)
    if at is None:
        return None
    try:
        url = urlsplit(data.get('url', ''))
        key = url.path.rstrip('/').split('/')[-1]
        if (url.scheme != 'https' or url.netloc != 'note.com' or url.query or url.fragment
                or not re.fullmatch(r'/[A-Za-z0-9_]+/n/n[a-z0-9]+/?', url.path)
                or data.get('noteKey') != key):
            return None
    except (ValueError, TypeError, AttributeError):
        return None
    return at if day <= at.date() and at <= now else None


PREPARED = {
    'publication_unknown', 'prepared_requires_review', 'prepared_no_publish',
    'published_verified',
}
FAILED = {
    'preflight_failed', 'network_unavailable', 'strategy_source_unavailable',
    'text_generation_failed', 'image_generation_failed', 'manifest_preflight_failed',
}
CONFIRMATION_WINDOW = dt.timedelta(minutes=90)


def review_receipts(receipts, day, now):
    dates = [stamp for receipt in receipts if (stamp := published_at(receipt, day, now))]
    if len(dates) > 1:
        return '二重起動', '同じ日付に複数の公開確認記録', max(dates)
    if dates:
        return '証跡確認', 'ローカルに公開確認receiptあり。現在の公開状態は照会していない', dates[0]
    return None


def review_health(health, due, now):
    matches_slot = (health.get('date') == due.date().isoformat()
                    and health.get('schema') == 'note-daily-health-v1')
    state = health.get('state') if matches_slot else None
    at = parse_timestamp(health.get('at'), now)
    if not isinstance(state, str) or not at or not due <= at <= now:
        state = None
    return state, at


def is_unconfirmed_attempt(state):
    return state in PREPARED


def unconfirmed_attempt(at, had_processing_error):
    suffix = '。処理の非0終了記録あり' if had_processing_error else ''
    return '結果不明', '公開確認receiptがない。自動再投稿しない' + suffix, at


def review_without_receipt(state, at, due, now):
    if state in {'skipped_editorial', 'skipped_insufficient_evidence'}:
        return '安全見送り', '根拠または題材不足による見送り。未公開', at
    if state == 'skipped_title_unverified':
        return '結果不明', '記事一覧または重複照合が確認できない', at
    if state in FAILED:
        return '失敗', '当該枠で準備/生成処理の失敗記録。公開成功ではない', at
    if now < due + CONFIRMATION_WINDOW:
        return '実行結果待ち', '予定枠の確認猶予内', due
    return None


def review_history(earlier_receipts, now):
    for earlier_day, receipt in earlier_receipts:
        stamp = published_at(receipt, earlier_day, now)
        if stamp:
            return '期限超過', '当該枠の証跡なし。最終公開確認receiptは過去枠', stamp
    return '証跡なし', '当該枠の公開確認・見送り記録なし', None
