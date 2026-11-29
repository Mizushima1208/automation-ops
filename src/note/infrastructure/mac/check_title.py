"""CLI adapter for the note title policy."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'domain'))
from editorial import title_is_available

if __name__ == '__main__':
    try:
        inventory = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
        if title_is_available(inventory, sys.argv[2]):
            sys.exit(0)
    except (ValueError, OSError, TypeError, AttributeError):
        pass
    sys.exit('skip: note inventory incomplete or title already in use')
