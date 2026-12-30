#!/bin/sh
cd "$(dirname "$0")/backend" || exit 1
[ -x .venv/bin/python ] || { echo "Run ./install.sh first."; exit 1; }
exec .venv/bin/python run.py "$@"
