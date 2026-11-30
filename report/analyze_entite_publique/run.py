#!/usr/bin/env python3
"""Lance le rapport entité publique (sorties dans ce dossier par défaut)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "invoice_sampling") not in sys.path:
    sys.path.insert(0, str(ROOT / "invoice_sampling"))

from invoice_sampling.scripts.run_analyze_entite_publique import main  # noqa: E402


if __name__ == "__main__":
    out = Path(__file__).resolve().parent
    argv = ["--out", str(out), *sys.argv[1:]]
    raise SystemExit(main(argv))
