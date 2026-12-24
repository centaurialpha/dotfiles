#!/usr/bin/env bash
hooks=$(dirname "$0")
input=$(cat)
env -u TMUX_PANE "$hooks/claude-state.sh" "$1" codex <<<"$input"

transcript=$(jq -r '.transcript_path // empty' <<<"$input")
[[ -r "$transcript" ]] || exit 0
usage=$(tac "$transcript" | grep -m1 '"primary":{.*"secondary":{' | jq -r '
  .payload.rate_limits
  | [.primary.used_percent, .primary.resets_at, .secondary.used_percent, .secondary.resets_at]
  | map(round) | join(" ")' 2>/dev/null)
[[ -n "$usage" ]] || exit 0
read -r u5 r5 u7 r7 <<<"$usage"
"$hooks/claude-usage.sh" "$u5" "$r5" "$u7" "$r7" codex
exit 0
