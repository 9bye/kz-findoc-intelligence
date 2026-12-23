"""ASGI entrypoint for uvicorn."""

from invoice_intelligence.api.app import create_app

app = create_app()
