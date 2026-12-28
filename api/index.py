"""Vercel Python Function entrypoint exporting the FastAPI application."""

import sys
from pathlib import Path

_SRC_DIR = str(Path(__file__).resolve().parents[1] / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from invoice_intelligence.api.app import create_app  # noqa: E402

app = create_app()
