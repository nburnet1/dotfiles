#!/bin/bash

# Load the palette selected by the `theme` command. A missing or invalid state
# always falls back to Dark Modern, so SketchyBar can start before installation.
STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
THEME_NAME=$(sed -n '1p' "$STATE_HOME/dotfiles/theme" 2>/dev/null)

case "$THEME_NAME" in
  amber80|bulwer|dark-modern|hyper90|snow-leopard|vfd90) ;;
  *) THEME_NAME="dark-modern" ;;
esac

if [ -n "${CONFIG_DIR:-}" ]; then
  THEME_DIR="$CONFIG_DIR/themes"
else
  THEME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)/themes"
fi

# shellcheck source=/dev/null
source "$THEME_DIR/$THEME_NAME.sh"
export DOTFILES_THEME="$THEME_NAME"
