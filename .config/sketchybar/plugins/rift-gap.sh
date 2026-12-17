#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
exec /usr/bin/python3 -B "$(dirname "$0")/rift-layout.py" "$@"
