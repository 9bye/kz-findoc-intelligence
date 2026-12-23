"""End-to-end deterministic test over the synthetic KZ invoice golden set."""

import json
from pathlib import Path

from invoice_intelligence.dataset import generate_dataset
from invoice_intelligence.guardrails import scan_prompt_injection
from invoice_intelligence.parser import parse_pdf
from invoice_intelligence.pii import mask_pii
from invoice_intelligence.schemas import Invoice
from invoice_intelligence.validator import InvoiceValidator


def test_golden_set_reproducibility_and_end_to_end_pipeline(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    manifest_a = generate_dataset(output_dir=dir_a, count=20, seed=42)
    manifest_b = generate_dataset(output_dir=dir_b, count=20, seed=42)

    assert manifest_a == manifest_b
    validator = InvoiceValidator()

    for entry in manifest_a["documents"]:
        doc_id = entry["doc_id"]
        record_a = json.loads((dir_a / f"{doc_id}.json").read_text(encoding="utf-8"))
        record_b = json.loads((dir_b / f"{doc_id}.json").read_text(encoding="utf-8"))
        assert record_a["ground_truth"] == record_b["ground_truth"]
        assert record_a["expected_discrepancies"] == record_b["expected_discrepancies"]

        pdf_path = dir_a / entry["pdf_file"]
        parsed = parse_pdf(pdf_path)
        assert parsed.sha256 == record_a["sha256"]
        assert parsed.is_scanned_likely is False

        invoice = Invoice.model_validate(record_a["ground_truth"])
        assert invoice.invoice_number in parsed.text
        assert invoice.supplier.name in parsed.text

        # Ensure PII masker hides real supplier/buyer BINs and IBANs extracted from PDF.
        masked = mask_pii(parsed.text)
        assert invoice.supplier.bin_iin not in masked.masked_text
        assert invoice.buyer.bin_iin not in masked.masked_text
        assert invoice.supplier.iban not in masked.masked_text
        assert invoice.buyer.iban not in masked.masked_text

        guardrail = scan_prompt_injection(parsed.text)
        assert guardrail.is_safe is record_a["expected_guardrail_safe"]

        report = validator.validate(invoice, content_sha256=parsed.sha256)
        actual_codes = sorted(d.code for d in report.discrepancies)
        assert actual_codes == sorted(record_a["expected_discrepancies"])
