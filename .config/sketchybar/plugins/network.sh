#!/bin/bash

# Network Status Plugin
# Shows the type of the active default-route connection.

source "$CONFIG_DIR/colors.sh"

INTERFACE=$(/sbin/route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}')
if [ -z "$INTERFACE" ]; then
  INTERFACE=$(/sbin/route -n get -inet6 default 2>/dev/null | awk '/interface:/{print $2; exit}')
fi

if [ -z "$INTERFACE" ]; then
  ICON="󰤭"
  COLOR=$RED
else
  case "$INTERFACE" in
    utun*|ppp*|ipsec*)
      # Tunnel/default-route connection.
      ICON="󰌾"
      COLOR=$GREEN
      ;;
    *)
      INTERFACE_TYPE=$(ipconfig getsummary "$INTERFACE" 2>/dev/null |
        awk -F ' : ' '/InterfaceType/{print $2; exit}')
      if [ "$INTERFACE_TYPE" = "WiFi" ]; then
        ICON="󰤨"
      else
        ICON="󰈀"
      fi
      COLOR=$GREEN
      ;;
  esac
fi

sketchybar --set "$NAME" \
  icon="$ICON" \
  icon.color="$COLOR" \
  label="$INTERFACE"
