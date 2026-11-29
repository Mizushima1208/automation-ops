"""A dated diary is collection evidence, never trade execution evidence."""
import datetime as dt

def recorded_in_slot(document, due, now):
    if (document.get('schema') != 'fx-daily-evidence-v1'
            or document.get('report_date_jst') != due.date().isoformat()):
        return None
    value = document.get('checked_at_jst')
    if not isinstance(value, str):
        return None
    try:
        at = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        at = at.astimezone(due.tzinfo) if at.tzinfo else at.replace(tzinfo=due.tzinfo)
    except ValueError:
        return None
    return at if due <= at <= now else None
