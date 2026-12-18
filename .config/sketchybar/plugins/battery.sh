#!/bin/bash

# Battery Plugin
# Shows battery percentage and charging status

GREEN=$1 ICON_COLOR=$2 YELLOW=$3 ORANGE=$4 RED=$5

status=$(pmset -g batt)
[[ "$status" =~ ([0-9]+)% ]] || exit 0
PERCENTAGE=${BASH_REMATCH[1]}

# Set icon and color based on battery level and charging state
if [[ "$status" == *"AC Power"* ]]; then
  ICON="󰂄"
  COLOR=$GREEN
elif [ "$PERCENTAGE" -gt 80 ]; then
  ICON="󰁹"
  COLOR=$GREEN
elif [ "$PERCENTAGE" -gt 60 ]; then
  ICON="󰂀"
  COLOR=$ICON_COLOR
elif [ "$PERCENTAGE" -gt 40 ]; then
  ICON="󰁾"
  COLOR=$YELLOW
elif [ "$PERCENTAGE" -gt 20 ]; then
  ICON="󰁻"
  COLOR=$ORANGE
else
  ICON="󰂃"
  COLOR=$RED
fi

sketchybar --set $NAME \
  icon="$ICON" \
  icon.color=$COLOR \
  label="${PERCENTAGE}%"
