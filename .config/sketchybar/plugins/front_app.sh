#!/bin/bash

# Front App Plugin
# Shows the currently focused application with its native icon
# Hides icon for apps without proper macOS icons

if [ "$SENDER" = "front_app_switched" ]; then
  # Apps that don't have proper macOS icons - hide the image
  case "$INFO" in
    "loginwindow"|""|"'localhost'"|"localhost")
      sketchybar --set $NAME \
        label="$INFO" \
        background.image.drawing=off
      ;;
    *)
      # SketchyBar falls back to a blank document when Launch Services
      # cannot resolve the name to a registered application.
      APP_PATH=""
      while IFS= read -r candidate; do
        if [ "${candidate##*/}" = "$INFO.app" ] && [ -d "$candidate" ]; then
          APP_PATH="$candidate"
          break
        fi
      done < <(/usr/bin/mdfind -name "$INFO.app" 2>/dev/null)
      if [ -n "$APP_PATH" ]; then
        sketchybar --set "$NAME" \
          label="$INFO" \
          label.padding_left=20 \
          background.image="app.$INFO" \
          background.image.drawing=on
      else
        sketchybar --set "$NAME" \
          label="$INFO" \
          label.padding_left=4 \
          background.image.drawing=off
      fi
      ;;
  esac
fi
