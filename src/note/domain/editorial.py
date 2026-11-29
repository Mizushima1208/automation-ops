"""Decisions about using an editorial candidate, without external access."""
import re
import unicodedata


def title_key(title):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", title).casefold())


def title_is_available(inventory, title):
    notes = inventory.get("notes")
    if (inventory.get("ok") is not True or not isinstance(notes, list) or not notes
            or inventory.get("count") != len(notes)):
        return False
    key = title_key(title)
    return bool(key) and all(
        isinstance(row, dict) and key != title_key(str(row.get("name", "")))
        for row in notes
    )
