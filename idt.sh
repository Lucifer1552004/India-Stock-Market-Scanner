#!/bin/sh
# Day Trader Skill for India - Mac / Linux launcher.  ./idt.sh morning   ./idt.sh setup   ./idt.sh help
DIR="$(cd "$(dirname "$0")" && pwd)"
export IDT_HOME="$DIR/trader"
exec python3 "$DIR/india-day-trader/tools/idt.py" "$@"
