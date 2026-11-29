"""Read-only checks of the Mac note entry point. Never print secret contents."""
import hashlib
import json
import os
import stat
import sys
from pathlib import Path
import re


def main():
    repo = Path(sys.argv[1]).resolve(strict=True)
    templates = Path(os.environ["NOTE_TEMPLATE_DIR"])
    secret = repo / "secret"
    envfile = Path(os.environ["NOTE_ENV_FILE"])
    state = Path(os.environ["NOTE_STATS_AUTH_STATE"])
    if templates.resolve(strict=True) != repo / "data/note/input/templates":
        raise ValueError("unexpected template directory")
    if secret.is_symlink() or stat.S_IMODE(secret.stat().st_mode) != 0o700:
        raise ValueError("secret directory is not private")
    for path, expected in ((envfile, "note.env"), (state, "note-browser-state.json")):
        if (path.is_symlink() or path.resolve(strict=True) != secret / expected
                or not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600
                or path.stat().st_uid != os.getuid()):
            raise ValueError("secret path or permissions mismatch")
    fields = set(re.findall(r"(?m)^([A-Z_][A-Z_0-9]*)=\S", envfile.read_text(encoding="utf-8")))
    if not {"NOTE_EMAIL", "NOTE_PASSWORD", "NOTE_USERNAME"} <= fields:
        raise ValueError("note settings missing")
    data = json.loads(state.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("cookies"), list) or not data["cookies"]:
        raise ValueError("note session file missing structural data")
    for name in ("ai_updates.md", "fx_experiment.md", "methodology_fallback.md"):
        path = templates/name
        if path.is_symlink(): raise ValueError("unexpected template redirect")
        payload = path.read_bytes()
        if not payload.strip(): raise ValueError("empty template")
        print(f"template {name}: sha256={hashlib.sha256(payload).hexdigest()}")
    print("note secret layout: paths, required fields and permissions verified")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError):
        sys.exit("note runtime layout verification failed (details suppressed)")
