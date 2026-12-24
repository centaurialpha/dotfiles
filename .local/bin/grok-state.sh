#!/usr/bin/env bash
hooks=$(dirname "$0")

if [[ "$1" == usage ]]; then
  report=$(timeout 30 grok usage 2>/dev/null)
  used=$(sed -nE 's/^Weekly limit: ([0-9]+).*/\1/p' <<<"$report")
  reset=$(sed -nE 's/^Next reset: ([A-Za-z]+ [0-9]+), ([0-9:]+)$/\1 \2/p' <<<"$report")
  [[ -n "$used" && -n "$reset" ]] || exit 0
  epoch=$(LC_ALL=C date -d "$reset" +%s) || exit 0
  ((epoch < $(date +%s) - 86400)) && epoch=$(LC_ALL=C date -d "$reset next year" +%s)
  exec "$hooks/claude-usage.sh" -1 0 "$used" "$epoch" grok
fi

input=$(cat)
[[ -n "$(jq -r '.subagentType // empty' <<<"$input")" ]] && exit 0
env -u GROK_SESSION_ID -u TMUX_PANE "$hooks/claude-state.sh" "$1" grok <<<"$input"

[[ "$1" == end ]] && exit 0
stamp="${XDG_RUNTIME_DIR:-/tmp}/grok-usage-checked"
[[ -n "$(find "$stamp" -mmin -10 2>/dev/null)" ]] && exit 0
touch "$stamp"
setsid -f "$0" usage </dev/null >/dev/null 2>&1
exit 0
