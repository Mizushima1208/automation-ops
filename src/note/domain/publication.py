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
