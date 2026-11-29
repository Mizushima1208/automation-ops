#!/bin/bash
# Default is read-only. --write-current writes today's diary once.
set -euo pipefail
D="$(cd -- "$(dirname -- "$0")/../infrastructure/mac" && pwd)"
root="${NOTE_TRADE_ROOT:-$HOME/src/trade-automate-gmo}"
mode=--dry-run
if [[ "${1:-}" == --write-current ]]; then mode=; shift; fi
args=()
if [[ -n "$mode" ]]; then args+=("$mode"); fi
[[ -z "${NOTE_PREFLIGHT_ROOT:-}" ]] || args+=(--preflight-root "$NOTE_PREFLIGHT_ROOT")
[[ -z "${NOTE_MCP_SUMMARY_FILE:-}" ]] || args+=(--mcp-summary "$NOTE_MCP_SUMMARY_FILE")
[[ $# == 0 ]] || exit 2
exec python3 -B "$D/fx_collect_for_note.py" --root "$root" --date "$(TZ=Asia/Tokyo date +%F)" ${args[@]+"${args[@]}"}
