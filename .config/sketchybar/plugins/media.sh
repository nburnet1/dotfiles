#!/bin/bash

# Media Plugin
# Shows currently playing media (Music, Spotify, etc.)

if LABEL=$(jq -er 'select(.state == "playing") | [.artist, .title] | map(select(. != null and . != "")) | join(" - ")' <<< "$INFO"); then
  sketchybar --set $NAME \
    icon="" \
    label="$LABEL" \
    drawing=on
else
  sketchybar --set $NAME drawing=off
fi
