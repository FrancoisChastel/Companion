#!/usr/bin/env bash
# One-time setup: create a venv, install dependencies, download the spaCy model.
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
EN_MODEL="${EN_SPACY_MODEL:-en_core_web_lg}"
FR_MODEL="${FR_SPACY_MODEL:-fr_core_news_md}"

echo "==> Creating virtual environment (.venv)"
"$PYTHON" -m venv .venv

echo "==> Upgrading pip"
.venv/bin/python -m pip install --quiet --upgrade pip wheel

echo "==> Installing dependencies"
.venv/bin/python -m pip install -r requirements.txt

echo "==> Downloading spaCy models: $EN_MODEL, $FR_MODEL"
.venv/bin/python -m spacy download "$EN_MODEL"
.venv/bin/python -m spacy download "$FR_MODEL"

echo "==> Done. Launch the app with:  ./run.sh"
