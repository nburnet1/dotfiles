#!/bin/bash

# Dotfiles Install Script
# Links configs for SketchyBar, Rift, nvim, themes, Finder, and wallpapers

DOTFILES_DIR="$(cd "$(dirname "$0")" && pwd)"

echo "Installing dotfiles from $DOTFILES_DIR"

for tool in rift rift-cli riftborders jq; do
  command -v "$tool" >/dev/null || { echo "Missing $tool; see README.md" >&2; exit 1; }
done
"$DOTFILES_DIR/bin/install-rift-wings" || exit 1
"$DOTFILES_DIR/bin/link-sol" || exit 1

mkdir -p "$HOME/.config/rift" || exit 1
config="$HOME/.config/rift/config.toml"
if [ -e "$config" ] && [ ! -L "$config" ]; then
  echo "Back up $config before installing." >&2
  exit 1
fi
ln -sfn "$DOTFILES_DIR/.config/rift/config.toml" "$config" || exit 1

# Run borders independently so restarting Rift Wings keeps the focus ring.
"$DOTFILES_DIR/bin/theme" borders || exit 1
brew services start acsandmann/tap/riftborders || exit 1

# Right Command becomes a spare F18 key; Left Command is unchanged.
"$DOTFILES_DIR/bin/install-key-remap" || exit 1

# Custom app font includes the Herdr ram alongside the upstream app icons.
mkdir -p "$HOME/Library/Fonts"
cp "$DOTFILES_DIR/.config/sketchybar/icons/dotfiles-app-font.ttf" "$HOME/Library/Fonts/"

# Create symlinks for sketchybar
echo "Linking sketchybar config..."
rm -rf ~/.config/sketchybar
ln -sf "$DOTFILES_DIR/.config/sketchybar" ~/.config/sketchybar
"$DOTFILES_DIR/bin/install-bar-helpers" || exit 1
"$DOTFILES_DIR/bin/install-shortcuts" || exit 1

if pgrep -x AeroSpace >/dev/null; then
  echo "Quit AeroSpace before running 'bin/start-rift-wings'."
else
  "$DOTFILES_DIR/bin/start-rift-wings" || exit 1
fi

# Create symlink for nvim (LazyVim)
echo "Linking nvim config..."
rm -rf ~/.config/nvim
ln -sf "$DOTFILES_DIR/.config/nvim" ~/.config/nvim

python3 "$DOTFILES_DIR/bin/link-intellij" || exit 1

if [ -d "${HERDR_APP_HOME:-$HOME/.config/herdr-app}" ]; then
  "$DOTFILES_DIR/bin/sync-herdr" || exit 1
fi

# Install the theme command (the default PATH setup includes ~/.local/bin).
echo "Linking theme command..."
mkdir -p ~/.local/bin
ln -sf "$DOTFILES_DIR/bin/theme" ~/.local/bin/theme
"$DOTFILES_DIR/bin/theme" setup || echo "Review editor integration messages above." >&2
"$DOTFILES_DIR/bin/sync-app-colors" all "$("$DOTFILES_DIR/bin/theme" current)"
if command -v starship >/dev/null 2>&1; then
  "$DOTFILES_DIR/bin/theme" starship || exit 1
fi
if [ -d /Applications/Ghostty.app ] || command -v ghostty >/dev/null 2>&1; then
  "$DOTFILES_DIR/bin/theme" ghostty || exit 1
fi

echo "Installing persistent iTerm2 theme profiles..."
python3 "$DOTFILES_DIR/bin/sync-iterm-profiles" --make-default

# Install native Finder Quick Actions. Only dotfiles-owned workflow names are
# managed; existing Services (including Claude's) are left untouched.
echo "Installing Finder Quick Actions..."
ln -sf "$DOTFILES_DIR/bin/finder-quick-action" ~/.local/bin/finder-quick-action
"$DOTFILES_DIR/bin/install-finder-quick-actions"

# Initialize the preference without changing the current desktop.
THEME_STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles"
mkdir -p "$THEME_STATE_DIR"
if [ ! -f "$THEME_STATE_DIR/theme" ]; then
  printf '%s\n' "dark-modern" > "$THEME_STATE_DIR/theme"
fi

# Copy wallpapers
echo "Copying wallpapers..."
mkdir -p ~/Pictures/Wallpapers
cp -n "$DOTFILES_DIR/wallpapers/"* ~/Pictures/Wallpapers/ 2>/dev/null || true

echo "Done! Restart services to apply changes:"
echo "  sketchybar --reload"
echo "  rift-cli execute config reload"
echo "  killall Finder  # only if Quick Actions are not visible"
echo "Run 'theme list' to see the available desktop themes."
