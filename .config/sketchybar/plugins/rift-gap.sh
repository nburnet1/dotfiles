#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [ "$#" -eq 0 ]; then
  # The persistent observer reads the initial snapshot itself on bar reload.
  signal=SIGURG
  [ "$SENDER" = rift_changed ] && signal=SIGWINCH
  if launchctl kill "$signal" "gui/$UID/local.dotfiles.bar.rift" 2>/dev/null; then
    exit 0
  fi
  "$CONFIG_DIR/plugins/workspaces.sh" rift_changed
fi
exec /usr/bin/python3 -B "$(dirname "$0")/rift-layout.py" "$@"
