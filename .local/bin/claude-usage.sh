#!/usr/bin/env bash
# Stores account usage for the qtile "claude" widget and signals it, only on change.
# Usage: claude-usage.sh USED_5H RESET_5H USED_7D RESET_7D [ACCOUNT]  (percent and epoch, -1/0 if unknown)
# Called from the status line of ~/.claude and ~/.claude-invera, and by codex-state.sh.
account=${5:-$(basename "${CLAUDE_CONFIG_DIR:-$HOME/.claude}")}
account=${account#.claude-}
[[ "$account" == .claude ]] && account=personal
dir="${XDG_RUNTIME_DIR:-/tmp}/claude-usage"
mkdir -p "$dir"
usage="${1:--1} ${2:-0} ${3:--1} ${4:-0}"
[[ "$(cat "$dir/$account" 2>/dev/null)" == "$usage" ]] && exit 0
printf '%s\n' "$usage" >"$dir/$account"
dbus-send --session --type=signal /dev/gabox/Claude dev.gabox.Claude.Changed 2>/dev/null
exit 0
