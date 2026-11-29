"""Bounded JSON input from the Mac filesystem."""
import json

def load(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 2_000_000:
        raise ValueError("unavailable, unsafe or oversize input")
    return json.loads(path.read_text(encoding="utf-8"))
