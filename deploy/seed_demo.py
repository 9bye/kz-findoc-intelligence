"""Idempotent demo seeder that uploads 3 synthetic KZ PDFs to the running API.

Usage:
    uv run python deploy/seed_demo.py --api-url http://127.0.0.1:8000
"""

import argparse
import random
import tempfile
from pathlib import Path

import httpx
from faker import Faker

from invoice_intelligence.dataset import (
    _build_invoice,
    _register_cyrillic_font,
    _render_invoice_pdf,
)

DEMO_SCENARIOS: tuple[tuple[str, str, int], ...] = (
    ("demo_01_valid_esf_kz.pdf", "valid", 101),
    ("demo_02_vat_mismatch_kz.pdf", "vat_mismatch", 202),
    ("demo_03_prompt_injection_guard.pdf", "prompt_injection", 303),
)


def seed_demo_documents(api_url: str, *, timeout: float = 120.0) -> list[dict[str, object]]:
    """Generate and upload synthetic KZ demo PDFs idempotently via ``POST /documents``."""
    base = api_url.rstrip("/")
    font_name = _register_cyrillic_font()
    results: list[dict[str, object]] = []

    with tempfile.TemporaryDirectory(prefix="findoc-demo-") as tmp_dir:
        out_dir = Path(tmp_dir)
        for idx, (filename, scenario, seed) in enumerate(DEMO_SCENARIOS, start=1):
            rng = random.Random(seed)
            fake = Faker("ru_RU")
            fake.seed_instance(seed)
            invoice, _issues, _safe, injection_note = _build_invoice(idx, scenario, rng, fake)
            pdf_path = out_dir / filename
            _render_invoice_pdf(pdf_path, invoice, font_name, idx % 2, injection_note)

            with pdf_path.open("rb") as fh:
                response = httpx.post(
                    f"{base}/documents",
                    params={"sync": "true"},
                    files={"file": (filename, fh, "application/pdf")},
                    timeout=timeout,
                )
            response.raise_for_status()
            payload = response.json()
            results.append(
                {
                    "filename": filename,
                    "scenario": scenario,
                    "http_status": response.status_code,
                    "document_id": payload.get("document_id"),
                    "status": payload.get("status"),
                    "idempotent_replay": payload.get("idempotent_replay", False),
                }
            )
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic KZ demo PDFs into the API.")
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Target FastAPI base URL (default: http://127.0.0.1:8000).",
    )
    parser.add_argument("--timeout", type=float, default=120.0, help="HTTP timeout in seconds.")
    args = parser.parse_args()

    results = seed_demo_documents(args.api_url, timeout=args.timeout)
    for item in results:
        replay = "replay" if item["idempotent_replay"] else "created"
        print(
            f"[{item['http_status']}] {item['filename']} ({item['scenario']}) -> "
            f"status={item['status']} ({replay}) id={item['document_id']}"
        )


if __name__ == "__main__":
    main()
