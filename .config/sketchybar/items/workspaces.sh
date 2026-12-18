#!/bin/bash


# Match Rift's zero-based workspace_names order.
WORKSPACES="1 2 3 4 5 6 7 8 9 A B C D E F G I M N O P Q R S T U V W X Y Z"
event=rift_changed
switch="$(command -v rift-cli) execute workspace switch"
if pgrep -x AeroSpace >/dev/null; then
  event=aerospace_workspace_change
  switch="$(command -v aerospace) workspace"
fi
sketchybar --add event "$event"

index=0
for sid in $WORKSPACES; do
  click="$switch $index"
  if [ "$event" = aerospace_workspace_change ]; then
    click="$switch $sid"
  fi
  sketchybar --add item space.$sid left \
             --set space.$sid \
                   drawing=off \
                   icon="$sid" \
                   icon.font="${WORKSPACE_FONT:-FiraCode Nerd Font Mono:Bold:11.0}" \
                   icon.padding_left=6 \
                   icon.padding_right=2 \
                   icon.color=$WORKSPACE_INACTIVE_FG \
                   icon.highlight_color=$WORKSPACE_ACTIVE_FG \
                   label.font="dotfiles-app-font:Regular:12.0" \
                   label.color=$LABEL_COLOR \
                   label.highlight_color=$WORKSPACE_ACTIVE_FG \
                   label.padding_left=0 \
                   label.padding_right=6 \
                   label.y_offset=-1 \
                   padding_left=1 \
                   padding_right=1 \
                   background.color=$BRACKET_COLOR \
                   background.border_color=$SUBTLE_COLOR \
                   background.border_width=1 \
                   background.corner_radius=$WORKSPACE_CORNER_RADIUS \
                   background.height=${WORKSPACE_HEIGHT:-20} \
                   background.drawing=off \
                   click_script="$click"
  index=$((index + 1))
done

if [ "$event" = aerospace_workspace_change ]; then
  sketchybar --add item workspace.observer left \
           --set workspace.observer \
                 drawing=off \
                 updates=on \
                 script="$PLUGIN_DIR/workspaces.sh $event" \
           --subscribe workspace.observer "$event" display_change system_woke
fi
