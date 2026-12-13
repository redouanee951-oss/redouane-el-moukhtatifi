#!/bin/sh
cd "$(dirname "$0")" || exit 1
python3 start.py || { echo 'Startup failed. Check Python 3.11+ and the error above. Press Enter.'; read -r answer; exit 1; }
