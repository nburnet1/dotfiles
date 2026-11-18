#!/bin/bash

# Network Speed Plugin - FelixKratz style
# Tracks the active default-route interface and updates both graphs.

source "$CONFIG_DIR/colors.sh"

CACHE_FILE="${TMPDIR:-/tmp}/sketchybar-network-${UID}.cache"
MAX_BYTES=5000000

# Follow whichever interface owns the default route (Wi-Fi, Ethernet, VPN,
# tethering, etc.) instead of assuming Wi-Fi is always en0.
INTERFACE=$(/sbin/route -n get default 2>/dev/null | awk '/interface:/{print $2; exit}')
if [ -z "$INTERFACE" ]; then
  INTERFACE=$(/sbin/route -n get -inet6 default 2>/dev/null | awk '/interface:/{print $2; exit}')
fi

if [ -z "$INTERFACE" ]; then
  : > "$CACHE_FILE"
  sketchybar --set net.speed label="offline" \
             --push net.down 0 \
             --push net.up 0
  exit 0
fi

# -n is important: without it netstat performs reverse-DNS lookups and can
# outlive the two-second refresh interval. Select the link row so the byte
# counters are not duplicated for every address on the interface.
CURRENT=$(/usr/sbin/netstat -ibn -I "$INTERFACE" 2>/dev/null |
  awk -v interface="$INTERFACE" \
    '$1 == interface && $3 ~ /^<Link#/ {print $7, $10; exit}')
read -r CURRENT_DOWN CURRENT_UP <<< "$CURRENT"

case "$CURRENT_DOWN:$CURRENT_UP" in
  *[!0-9:]*|:*|*:)
    sketchybar --set net.speed label="offline" \
               --push net.down 0 \
               --push net.up 0
    exit 0
    ;;
esac

NOW=$(date +%s)
PREV_INTERFACE=""
PREV_TIME=0
PREV_DOWN=$CURRENT_DOWN
PREV_UP=$CURRENT_UP
read -r PREV_INTERFACE PREV_TIME PREV_DOWN PREV_UP < "$CACHE_FILE" 2>/dev/null || true
printf '%s %s %s %s\n' "$INTERFACE" "$NOW" "$CURRENT_DOWN" "$CURRENT_UP" > "$CACHE_FILE"

DOWN_RATE=0
UP_RATE=0
ELAPSED=$((NOW - PREV_TIME))
if [ "$INTERFACE" = "$PREV_INTERFACE" ] &&
   [ "$ELAPSED" -gt 0 ] &&
   [ "$CURRENT_DOWN" -ge "$PREV_DOWN" ] &&
   [ "$CURRENT_UP" -ge "$PREV_UP" ]; then
  DOWN_RATE=$(((CURRENT_DOWN - PREV_DOWN) / ELAPSED))
  UP_RATE=$(((CURRENT_UP - PREV_UP) / ELAPSED))
fi

# Format the label and normalize both graph values in one awk process.
read -r SPEED_LABEL DOWN_NORM UP_NORM <<< "$(
  awk -v down="$DOWN_RATE" -v up="$UP_RATE" -v max="$MAX_BYTES" '
    function speed(bytes) {
      if (bytes >= 1073741824) return sprintf("%.1fG", bytes / 1073741824)
      if (bytes >= 1048576)    return sprintf("%.1fM", bytes / 1048576)
      if (bytes >= 1024)       return sprintf("%.0fK", bytes / 1024)
      return sprintf("%dB", bytes)
    }
    BEGIN {
      if (down == 0 && up == 0) label = "0B/s"
      else if (down >= up)      label = "↓" speed(down) "/s"
      else                      label = "↑" speed(up) "/s"

      down_norm = down / max
      up_norm = up / max
      if (down_norm > 1) down_norm = 1
      if (up_norm > 1) up_norm = 1
      printf "%s %.4f %.4f\n", label, down_norm, up_norm
    }
  '
)"

# Update label and push to both graphs
sketchybar --set net.speed label="$SPEED_LABEL" \
           --push net.down "$DOWN_NORM" \
           --push net.up "$UP_NORM"
