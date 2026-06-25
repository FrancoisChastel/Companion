#!/usr/bin/env bash
# Launch the CompanionAI menu-bar app.
set -euo pipefail

cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
  echo "No .venv found. Run ./setup.sh first." >&2
  exit 1
fi

export PYTHONPATH="$PWD/src${PYTHONPATH:+:$PYTHONPATH}"
exec .venv/bin/python -m companion_ai.app
