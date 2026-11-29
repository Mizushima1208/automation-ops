#!/bin/bash
# Produce metrics JSON; the scheduler verifies the inputs and decides whether
# any editorial update can replace its current official recommendation.
set -euo pipefail
D="$(cd -- "$(dirname -- "$0")/../infrastructure/mac" && pwd)"
root="${NOTE_TRADE_ROOT:-$HOME/src/trade-automate-gmo}"
exec python3 -B "$D/note_weekly_metrics.py" --articles-root "$root/reports/note-articles" --receipts-root "$root/reports/note-publications" "$@"
