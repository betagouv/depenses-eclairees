#!/usr/bin/env bash
# Install from the project root (directory that contains pyproject.toml).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
if [[ ! -f pyproject.toml ]]; then
  echo "pyproject.toml introuvable. Ne pas lancer depuis rag_search/rag_search/ (package Python)."
  echo "Utilisez: cd $(dirname "$ROOT")/rag_search && ./install.sh"
  exit 1
fi
pip install -e ".[dev,ui]"
echo "CLI:  python -m rag_search --input data/inbox --markdown data/markdown --meta data/meta"
echo "UI:   streamlit run app.py"