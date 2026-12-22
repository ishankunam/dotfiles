#!/bin/sh

# The $NAME variable is passed from sketchybar and holds the name of
# the item invoking this script:
# https://felixkratz.github.io/SketchyBar/config/events#events-and-scripting

case "$SENDER" in
  mouse.entered)
    "${BAR_NAME:-sketchybar}" --set clock_group background.color=0xc0484058
    exec python3 "$CONFIG_DIR/plugins/calendar_popup.py" open
    ;;
  mouse.exited|mouse.exited.global)
    exec "${BAR_NAME:-sketchybar}" --set clock_group background.color=0x99282a36
    ;;
esac

# Draw the time, then schedule the next run for the next minute boundary.
# The timer fires once a minute instead of polling, so the label changes within
# about a second of the real minute. The system_woke event and any mouse event
# also land here and re-align the timer, so a sleep cannot leave it out of phase.
# One date call supplies the label and the delay, so the two always match.
set -- $(LC_TIME=C date '+%-I:%M %p %S')
seconds=${3#0}
"${BAR_NAME:-sketchybar}" --set "$NAME" label="$1 $2" update_freq=$((60 - ${seconds:-0}))
