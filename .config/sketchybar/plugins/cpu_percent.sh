#!/bin/bash

# CPU Plugin - FelixKratz style
# Updates percentage label and pushes to system graph
# Color changes based on load level

source "$CONFIG_DIR/colors.sh"

# Summing ps samples is much cheaper than keeping `top -l 2` alive for over a
# second on every two-second refresh. macOS reports process CPU per core, so
# divide by the number of logical CPUs for whole-system utilization.
CORE_COUNT=$(sysctl -n hw.logicalcpu 2>/dev/null)
case "$CORE_COUNT" in
  ''|*[!0-9]*) CORE_COUNT=1 ;;
esac

read -r TOTAL TOTAL_NORM <<< "$(
  ps -A -o %cpu= | awk -v cores="$CORE_COUNT" '
    { total += $1 }
    END {
      total /= cores
      if (total < 0) total = 0
      if (total > 100) total = 100
      printf "%.0f %.4f\n", total, total / 100
    }
  '
)"

if [ -z "$TOTAL" ]; then
  TOTAL=0
  TOTAL_NORM=0
fi

# Color based on load (with graph fill colors)
if [ "$TOTAL" -ge 80 ]; then
  COLOR=$RED
  GRAPH_COLOR=$RED
  FILL_COLOR=$RED_FILL_COLOR
elif [ "$TOTAL" -ge 60 ]; then
  COLOR=$ORANGE
  GRAPH_COLOR=$ORANGE
  FILL_COLOR=$ORANGE_FILL_COLOR
elif [ "$TOTAL" -ge 40 ]; then
  COLOR=$YELLOW
  GRAPH_COLOR=$YELLOW
  FILL_COLOR=$YELLOW_FILL_COLOR
else
  COLOR=$LABEL_COLOR
  GRAPH_COLOR=$ACCENT_COLOR
  FILL_COLOR=$ACCENT_FILL_COLOR
fi

# Update label, graph color, and push data
sketchybar --set cpu.percent label="${TOTAL}%" label.color=$COLOR \
           --set cpu.sys graph.color=$GRAPH_COLOR graph.fill_color=$FILL_COLOR \
           --push cpu.sys $TOTAL_NORM
