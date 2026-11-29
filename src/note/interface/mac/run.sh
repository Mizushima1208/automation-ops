#!/bin/bash
# Compose the existing posting flow from the repository's local layout.
set -eu
repo="$(cd -- "$(dirname -- "$0")/../../../.." && pwd)"
if [ "${1:-}" = --feedback-fixture ]; then
    case "$repo" in /tmp/note-feedback-fixture.*/home/*|/private/tmp/note-feedback-fixture.*/home/*) ;; *) exit 2;; esac
fi
export NOTE_TRADE_ROOT="${NOTE_TRADE_ROOT:-$HOME/src/trade-automate-gmo}"
export NOTE_RUNTIME_ROOT="$repo/data/note/input"
export NOTE_TEMPLATE_DIR="$NOTE_RUNTIME_ROOT/templates"
export NOTE_OUTPUT_DIR="$repo/data/note/output"
export NOTE_WORK_DIR="$NOTE_OUTPUT_DIR/work"
export NOTE_LOG_DIR="$NOTE_OUTPUT_DIR/logs"
export NOTE_LOCK_PATH="$NOTE_TRADE_ROOT/logs/.note-daily.lock"
export NOTE_LEGACY_LOG_ALIAS=1
export NOTE_QUALITY_PATH="$NOTE_RUNTIME_ROOT/prompts/note_winning_patterns.md"
export NOTE_FX_REPORTS_DIR="$NOTE_RUNTIME_ROOT/fx-source"
export NOTE_DIARY_DIR="$NOTE_RUNTIME_ROOT/fx-daily-diary"
export NOTE_AI_UPDATES_DIR="$NOTE_RUNTIME_ROOT/ai-updates"
export NOTE_ENV_FILE="$repo/secret/note.env"
export NOTE_STATS_AUTH_STATE="$repo/secret/note-browser-state.json"
export NOTE_NODE="${NOTE_NODE:-/opt/homebrew/bin/node}"
export NOTE_RUN_MODE="${NOTE_RUN_MODE:-publish}"
if [ "${1:-}" = --verify-layout ]; then
    [ "$#" = 1 ] || exit 2
    exec /usr/bin/python3 -B "$repo/src/note/infrastructure/mac/verify_runtime_layout.py" "$repo"
fi
if [ "${1:-}" = --health ]; then
    shift
    exec /usr/bin/python3 "$repo/src/note/infrastructure/mac/note_health.py" \
        --root "$NOTE_TRADE_ROOT" --note-root "$NOTE_RUNTIME_ROOT" --reports-root "$NOTE_OUTPUT_DIR" \
        --lock-path "$NOTE_LOCK_PATH" --publisher "$repo/src/note/infrastructure/browser/post-with-images.js" \
        --node "$NOTE_NODE" "$@"
fi
exec /bin/bash "$repo/src/note/application/publish_article.sh" "$@"
