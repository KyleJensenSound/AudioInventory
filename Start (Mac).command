#!/bin/bash
cd "$(dirname "$0")"
if command -v python3 >/dev/null 2>&1 && python3 -c "import tkinter" 2>/dev/null; then
  exec python3 AudioInventory.py
fi
echo "Python 3 with Tkinter was not found."
echo "Install Python from https://www.python.org/downloads/macos/ and run this again."
read -n 1 -s -r -p "Press any key to close"
