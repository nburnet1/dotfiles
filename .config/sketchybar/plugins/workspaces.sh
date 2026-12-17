#!/bin/bash

# Updates all workspaces and their app icons in one pass.

source "$CONFIG_DIR/colors.sh"

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

WORKSPACES="1 2 3 4 5 6 7 8 9 A B C D E F G I M N O P Q R S T U V W X Y Z"

# Load the generated app-icon lookup once rather than spawning it for every
# app in every workspace.
source "$CONFIG_DIR/plugins/icon_map.sh"

# Keep the previous bar state if the window manager is restarting.
if [ "$1" = aerospace_workspace_change ]; then
  CURRENT_WORKSPACE=${FOCUSED_WORKSPACE:-$(aerospace list-workspaces --focused)} || exit 0
  WINDOWS=$(aerospace list-windows --all --format '%{workspace}|%{app-name}') || exit 0
else
  snapshot=$(rift-cli query workspaces | jq -er '
    (map(select(.is_focused))[0] // map(select(.is_active))[0]).name // error("no workspace"),
    (.[] | .name as $name | .windows[] | select(.app_name) | "\($name)|\(.app_name)")
  ') || exit 0
  CURRENT_WORKSPACE=${snapshot%%$'\n'*}
  WINDOWS=${snapshot#"$CURRENT_WORKSPACE"}
fi

updates=()

for sid in $WORKSPACES; do
  ICON_STRIP=""
  APP_COUNT=0

  while IFS='|' read -r workspace app; do
    [ "$workspace" = "$sid" ] || continue
    [ -n "$app" ] || continue
    [ "$APP_COUNT" -lt 3 ] || continue

    __icon_map "$app"
    [ -n "$icon_result" ] && ICON_STRIP+="$icon_result"
    APP_COUNT=$((APP_COUNT + 1))
  done <<< "$WINDOWS"

  if [ "$sid" = "$CURRENT_WORKSPACE" ]; then
    updates+=(
      --set "space.$sid"
      drawing=on
      icon.highlight=on
      label.highlight=on
      "label=$ICON_STRIP"
      background.drawing=on
      "background.color=$WORKSPACE_ACTIVE_BG"
      "background.border_color=$WORKSPACE_ACTIVE_BG"
      background.border_width=2
    )
  elif [ "$APP_COUNT" -gt 0 ]; then
    updates+=(
      --set "space.$sid"
      drawing=on
      icon.highlight=off
      label.highlight=off
      "label=$ICON_STRIP"
      background.drawing=on
      background.color=0x00000000
      "background.border_color=$SUBTLE_COLOR"
      background.border_width=1
    )
  else
    updates+=(--set "space.$sid" drawing=off)
  fi
done

sketchybar "${updates[@]}"
