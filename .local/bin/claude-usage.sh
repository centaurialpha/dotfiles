#!/usr/bin/env bash
# Stores usage for the qtile "claude" widget and signals it, only on change.
# Usage: claude-usage.sh USED_5H RESET_5H USED_7D RESET_7D [AGENT]  (percent and epoch, -1/0 if unknown)
# Called from the Claude status line and by codex-state.sh.
agent=${5:-claude}
dir="${XDG_RUNTIME_DIR:-/tmp}/claude-usage"
mkdir -p "$dir"
usage="${1:--1} ${2:-0} ${3:--1} ${4:-0}"
[[ "$(cat "$dir/$agent" 2>/dev/null)" == "$usage" ]] && exit 0
printf '%s\n' "$usage" >"$dir/$agent"
dbus-send --session --type=signal /dev/gabox/Claude dev.gabox.Claude.Changed 2>/dev/null
exit 0
