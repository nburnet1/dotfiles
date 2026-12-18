#!/bin/bash

# Volume Plugin
# Shows current volume level

SUBTLE_COLOR=$1 ICON_COLOR=$2

if [ "$SENDER" = volume_change ] && [[ "$INFO" =~ ^[0-9]+$ ]]; then
  VOLUME=$INFO
  MUTED=false
else
  IFS=', ' read -r VOLUME MUTED <<< "$(osascript -e 'tell (get volume settings) to return {output volume, output muted}')"
fi

if [ "$MUTED" = "true" ] || [ "$VOLUME" -eq 0 ]; then
  ICON="󰝟"
  COLOR=$SUBTLE_COLOR
elif [ "$VOLUME" -gt 66 ]; then
  ICON="󰕾"
  COLOR=$ICON_COLOR
elif [ "$VOLUME" -gt 33 ]; then
  ICON="󰖀"
  COLOR=$ICON_COLOR
else
  ICON="󰕿"
  COLOR=$ICON_COLOR
fi

sketchybar --set $NAME \
  icon="$ICON" \
  icon.color=$COLOR \
  label="${VOLUME}%"
