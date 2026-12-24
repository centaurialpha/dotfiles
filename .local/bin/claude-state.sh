#!/usr/bin/env bash
# Writes this session's state for the qtile "claude" widget and signals it to redraw.
# Usage: claude-state.sh working|waiting|done|end [ACCOUNT]
# Shared by ~/.claude and ~/.claude-invera; the account comes from CLAUDE_CONFIG_DIR.
[[ -n "$GROK_SESSION_ID" ]] && exit 0
state=$1
account=${2:-$(basename "${CLAUDE_CONFIG_DIR:-$HOME/.claude}")}
account=${account#.claude-}
[[ "$account" == .claude ]] && account=personal
id=$(jq -r '.session_id // empty')
[[ -n "$id" ]] || exit 0
dir="${XDG_RUNTIME_DIR:-/tmp}/claude-state/$account"
mkdir -p "$dir"
file="$dir/$id"

if [[ "$state" == end ]]; then
  rm -f "$file"
else
  # Same state as before: nothing to redraw, skip the signal.
  [[ "$(cat "$file" 2>/dev/null)" == "$state" ]] && exit 0
  printf '%s\n' "$state" >"$file"
fi

# Bell on the pane: st marks its window urgent only when unfocused, so the qtile
# group with the waiting session lights up in the GroupBox.
if [[ "$state" == waiting && -n "$TMUX_PANE" ]]; then
  tty=$(tmux display -p -t "$TMUX_PANE" '#{pane_tty}' 2>/dev/null)
  [[ -w "$tty" ]] && printf '\a' >"$tty"
fi

# Tell the qtile widget to redraw; a few milliseconds, no qtile client startup.
dbus-send --session --type=signal /dev/gabox/Claude dev.gabox.Claude.Changed 2>/dev/null
exit 0
