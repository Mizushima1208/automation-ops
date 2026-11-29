#!/bin/bash
# Validate an existing affiliate report; no clicks or account mutations.
set -euo pipefail
D="$(cd -- "$(dirname -- "$0")/../infrastructure/mac" && pwd)"
exec python3 -B "$D/note_affiliate_import.py" "$@"
