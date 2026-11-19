#!/bin/bash

# AeroSpace Workspace Items for SketchyBar
# Based on FelixKratz's dotfiles style

source "$CONFIG_DIR/colors.sh"

# Define all workspaces (matching aerospace config)
WORKSPACES="1 2 3 4 5 6 7 8 9 A B C D E F G I M N O P Q R S T U V W X Y Z"

for sid in $WORKSPACES; do
  sketchybar --add item space.$sid left \
             --set space.$sid \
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
                   click_script="aerospace workspace $sid"
done

# One hidden observer updates every workspace in a single pass. Previously
# each workspace launched its own shell and AeroSpace query for every change.
sketchybar --add item aerospace.observer left \
           --set aerospace.observer \
                 drawing=off \
                 updates=on \
                 script="$PLUGIN_DIR/aerospace.sh" \
           --subscribe aerospace.observer aerospace_workspace_change
