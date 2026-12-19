#!/bin/bash
# Finder launches Rift Wings without Homebrew on PATH.
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
bar=$(command -v sketchybar) || exit 1
for event in workspace_changed windows_changed layout_changed; do
  # Rift appends event JSON; let sh consume it as $0.
  rift-cli subscribe cli --event "$event" --command /bin/sh --args -c \
    --args "exec '$bar' --trigger rift_changed"
done
if pgrep -x sketchybar >/dev/null; then
  exec "$bar" --reload
fi
exec "$bar"
