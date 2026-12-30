#!/bin/bash
set -e
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export CONFIG_DIR="$HOME/.config/sketchybar"
source "$CONFIG_DIR/colors.sh"
case "$1" in
  monitor)
    bar_pid=$(pgrep -o -x -u "$UID" sketchybar) || exit 0
    export BAR_EXECUTABLE="$(command -v sketchybar)"
    exec "$HOME/.local/bin/dotfiles-bar-monitor" "$bar_pid"
    ;;
  rift)
    exec /usr/bin/python3 -B "$CONFIG_DIR/plugins/rift-layout.py" --watch
    ;;
esac
