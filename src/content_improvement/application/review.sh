#!/bin/bash
# Shared entry point; each input path is independent and failures do not publish.
set -euo pipefail
code="$(cd -- "$(dirname -- "$0")/../infrastructure" && pwd)"
root="${NOTE_TRADE_ROOT:-$HOME/src/trade-automate-gmo}"
checkout="$(cd -- "$code/../../.." && pwd)"
export PYTHONPATH="$checkout${PYTHONPATH:+:$PYTHONPATH}"
mode="${1:-}"
case "$mode" in
  note-weekly)
    shift
    exec python3 -B -m src.content_improvement.infrastructure.mac.note_weekly_metrics --articles-root "$root/reports/note-articles" --receipts-root "$root/reports/note-publications" "$@"
    ;;
  note-snapshot)
    shift
    exec "${NOTE_NODE:-node}" "$code/browser/note_stats_feedback.mjs" "$@"
    ;;
  affiliate)
    shift
    exec python3 -B -m src.content_improvement.infrastructure.mac.note_affiliate_import "$@"
    ;;
  *)
    printf 'Usage: bash review.sh {note-weekly|note-snapshot|affiliate} [options]\n' >&2
    exit 2
    ;;
esac
