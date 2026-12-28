#!/bin/bash
# Finder launches Rift Wings without Homebrew on PATH.
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if pgrep -x StableBar >/dev/null; then
  # Rift restarts invalidate Mach subscriptions without closing their readers.
  # StableBar reconnects when its own subscription process exits.
  for pid in $(pgrep -x -u "$UID" StableBar); do
    for child in $(pgrep -x -P "$pid" rift-cli); do
      case "$(ps -p "$child" -o command=)" in
        */rift-cli" subscribe mach *") kill -TERM "$child" ;;
      esac
    done
  done
  # StableBar subscribes separately. Keep borders and wings updated directly.
  observer="gui/$UID/local.dotfiles.bar.rift"
  trigger="exec /bin/launchctl kill SIGWINCH $observer"
else
  bar=$(command -v sketchybar) || exit 1
  trigger="exec '$bar' --trigger rift_changed"
fi
for event in workspace_changed windows_changed layout_changed; do
  # Rift appends event JSON; let sh consume it as $0.
  rift-cli subscribe cli --event "$event" --command /bin/sh --args -c \
    --args "$trigger"
done
if [ -n "${observer:-}" ]; then
  exec /bin/launchctl kill SIGURG "$observer"
fi
if pgrep -x sketchybar >/dev/null; then
  exec "$bar" --reload
fi
exec "$bar"
