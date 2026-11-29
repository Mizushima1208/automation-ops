#!/bin/bash
# Keep the current sender, recipients and schedule. PREVIEW exits before dispatch.
set -eu
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
REPORT=$(/usr/bin/python3 -B "$HOME/.local/bin/automation_state.py" --header)
if [ "${PREVIEW:-0}" = "1" ]; then
  printf '%s\n' "$REPORT"
  exit 0
fi
SUBJECT=${REPORT%%$'\n'*}
SUBJECT=${SUBJECT#件名: }
BODY=${REPORT#*$'\n'}
printf '%s\n' "$BODY" | "$HOME/.local/bin/send_alert_email.sh" "$SUBJECT"
