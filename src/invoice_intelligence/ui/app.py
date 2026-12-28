"""Streamlit HITL Review UI & Quality Dashboard for kz-findoc-intelligence.

Launch locally (in a second terminal alongside FastAPI):
    uv run streamlit run src/invoice_intelligence/ui/app.py
"""

from __future__ import annotations

import csv
import os
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import streamlit as st

from invoice_intelligence.ui.client import ApiClient, ApiClientError
from invoice_intelligence.ui.visualizer import (
    STATUS_COLORS,
    draw_evidence_bboxes,
    render_pdf_page,
)

_BENCHMARK_CSV = Path("docs/model_benchmark_summary.csv")
_STATUS_OPTIONS = ["(all)", "pending", "processing", "processed", "quarantined", "failed",
                   "scanned_needs_ocr"]
_REVIEW_STATUS_OPTIONS = ["(all)", "auto_accepted", "needs_review", "ambiguous",
                          "approved", "rejected", "missing"]
_DOC_TYPE_OPTIONS = ["(all)", "invoice", "contract", "act"]


def _badge_html(label: str, value: str | None) -> str:
    val = value or "—"
    color = STATUS_COLORS.get(val, "#334155")
    return (
        f"<span style='display:inline-block;padding:2px 8px;margin-right:6px;"
        f"border-radius:10px;background:{color};color:#fff;font-size:0.8rem;'>"
        f"{label}: <b>{val}</b></span>"
    )


def _format_decimal_input(value: Any) -> str:
    return "" if value is None else str(value)


def _parse_optional_decimal(raw: str, field_label: str) -> Decimal | None:
    cleaned = raw.strip().replace(" ", "")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_label} must be a valid decimal number.") from exc


def _parse_optional_date(raw: str, field_label: str) -> date | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{field_label} must be ISO format YYYY-MM-DD.") from exc


def _get_current_field_defaults(doc: dict[str, Any]) -> dict[str, Any]:
    extracted = doc.get("extracted") or doc.get("invoice") or {}
    overrides = doc.get("human_overrides") or {}
    supplier = extracted.get("supplier") or {}
    return {
        "invoice_number": overrides.get(
            "invoice_number",
            extracted.get("invoice_number") or extracted.get("document_number") or "",
        ),
        "invoice_date": overrides.get(
            "invoice_date",
            extracted.get("invoice_date") or extracted.get("document_date") or "",
        ),
        "currency": overrides.get("currency", extracted.get("currency") or ""),
        "total_amount": overrides.get("total_amount", extracted.get("total_amount")),
        "supplier_name": overrides.get("supplier_name", supplier.get("name") or ""),
        "supplier_bin_iin": overrides.get("supplier_bin_iin", supplier.get("bin_iin") or ""),
        "vat_mode": overrides.get("vat_mode", extracted.get("vat_mode") or ""),
        "vat_amount": overrides.get("vat_amount", extracted.get("vat_amount")),
    }


def _render_sidebar() -> tuple[str, str, dict[str, Any] | None]:
    st.sidebar.title("kz-findoc-intelligence")
    st.sidebar.caption("Local-first HITL Review & Quality Console (Phase 6)")

    default_url = os.getenv("INVOICE_API_URL", "http://localhost:8000")
    api_url = st.sidebar.text_input("FastAPI Base URL", value=default_url).strip()
    reviewer = st.sidebar.text_input("Reviewer Name", value="Rauan Togyzbai").strip()

    if st.sidebar.button("Refresh", use_container_width=True):
        st.rerun()

    health_data: dict[str, Any] | None = None
    try:
        with ApiClient(api_url, timeout=5.0) as client:
            health_data = client.health()
        st.sidebar.success(
            f"API online · `{health_data.get('provider')}` / `{health_data.get('model')}` "
            f"({health_data.get('app_env')})"
        )
    except ApiClientError as exc:
        st.sidebar.error(f"API unreachable: {exc.detail}")
        st.sidebar.code(
            "uv run uvicorn invoice_intelligence.api.main:app --reload",
            language="bash",
        )

    st.sidebar.divider()
    st.sidebar.markdown("**Evidence Legend**")
    legend = "".join(
        f"<div style='margin:2px 0;'>"
        f"<span style='display:inline-block;width:10px;height:10px;border-radius:2px;"
        f"background:{color};margin-right:6px;'></span>{name}</div>"
        for name, color in STATUS_COLORS.items()
    )
    st.sidebar.markdown(legend, unsafe_allow_html=True)
    return api_url, reviewer, health_data


def _render_upload_tab(api_url: str) -> None:
    st.subheader("Upload & Process PDF Document")
    uploaded = st.file_uploader("Select invoice, contract, or act PDF", type=["pdf"])
    col1, col2, col3 = st.columns(3)
    with col1:
        sync_mode = st.checkbox("Process inline (sync=true)", value=True)
    with col2:
        force_reprocess = st.checkbox("Force reprocess (new run_version)", value=False)
    with col3:
        retry_mode = st.checkbox("Retry failed / scanned_needs_ocr", value=False)

    if st.button("Upload & Process", type="primary", disabled=uploaded is None):
        assert uploaded is not None
        raw_bytes = uploaded.getvalue()
        with st.spinner("Sending PDF to FastAPI pipeline..."):
            try:
                with ApiClient(api_url) as client:
                    res = client.upload_document(
                        raw_bytes,
                        uploaded.name,
                        sync=sync_mode,
                        retry=retry_mode,
                        force_reprocess=force_reprocess,
                    )
            except ApiClientError as exc:
                st.error(f"Upload failed: {exc.detail}")
                return

        doc_id = res["document_id"]
        pdf_cache: dict[str, bytes] = st.session_state.setdefault("pdf_cache", {})
        pdf_cache[doc_id] = raw_bytes
        st.session_state["selected_doc_id"] = doc_id

        replay_label = " (idempotent replay)" if res.get("idempotent_replay") else ""
        st.success(f"Document `{doc_id}` saved{replay_label} — status: `{res.get('status')}`")
        st.json(res)


def _render_evidence_preview(doc: dict[str, Any]) -> None:
    doc_id = doc["document_id"]
    evidence: dict[str, Any] = doc.get("evidence") or {}
    runs = doc.get("extraction_runs") or []
    current_run = next((r for r in reversed(runs) if r.get("is_current", True)), None)
    default_dpi = int((current_run or {}).get("ocr_dpi") or 200)
    page_count = max(1, int(doc.get("page_count") or 1))

    pdf_cache: dict[str, bytes] = st.session_state.setdefault("pdf_cache", {})
    pdf_bytes = pdf_cache.get(doc_id)

    st.markdown("#### PDF Page Preview & Bounding-Box Evidence")
    if pdf_bytes is None:
        attached = st.file_uploader(
            "Attach local PDF for bbox preview (in-memory only)",
            type=["pdf"],
            key=f"attach_pdf_{doc_id}",
        )
        if attached is not None:
            pdf_bytes = attached.getvalue()
            pdf_cache[doc_id] = pdf_bytes

    if pdf_bytes is not None:
        c1, c2 = st.columns([1, 2])
        with c1:
            page_num = st.number_input(
                "Page",
                min_value=1,
                max_value=page_count,
                value=1,
                step=1,
                key=f"page_num_{doc_id}",
            )
        page_bbox_fields = [
            name
            for name, entry in evidence.items()
            if isinstance(entry, dict)
            and entry.get("source_page") == int(page_num)
            and entry.get("source_bbox")
        ]
        with c2:
            selected = st.multiselect(
                "Highlight evidence fields",
                options=page_bbox_fields,
                default=page_bbox_fields,
                key=f"bbox_fields_{doc_id}_{page_num}",
            )
        try:
            page_img = render_pdf_page(pdf_bytes, int(page_num), dpi=default_dpi)
            annotated, drawn = draw_evidence_bboxes(
                page_img,
                evidence,
                page_number=int(page_num),
                selected_fields=set(selected),
            )
            st.image(annotated, use_container_width=True)
            if drawn:
                st.caption(f"Highlighted boxes on page {int(page_num)}: {', '.join(drawn)}")
            else:
                st.caption(f"No bounding-box evidence attached to page {int(page_num)}.")
        except Exception as exc:
            st.warning(f"Preview unavailable: {exc}")
    else:
        st.info("Upload via Tab 1 or attach the local PDF above to inspect bbox highlights.")

    st.markdown("#### Field Evidence (PII-Safe)")
    if evidence:
        rows = [
            {
                "field_name": name,
                "value": "" if entry.get("value") is None else str(entry.get("value")),
                "page": entry.get("source_page"),
                "method": entry.get("extraction_method"),
                "ocr_conf": entry.get("ocr_confidence"),
                "review_status": entry.get("review_status"),
                "reasons": ", ".join(entry.get("review_reasons") or []),
                "source_text": entry.get("source_text") or "",
            }
            for name, entry in evidence.items()
            if isinstance(entry, dict)
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.caption("No evidence records available for this document.")


def _render_review_form(api_url: str, reviewer: str, doc: dict[str, Any]) -> None:
    doc_id = doc["document_id"]
    st.markdown("#### Human-in-the-Loop Decision")
    if doc.get("status") in ("pending", "processing"):
        st.warning(f"Review is disabled while status is `{doc.get('status')}`.")
        return

    defaults = _get_current_field_defaults(doc)
    decision_labels = {
        "Approve as extracted": "approved",
        "Save edited fields & approve": "edited",
        "Reject document": "rejected",
    }

    with st.form(key=f"review_form_{doc_id}"):
        choice = st.radio("Decision", list(decision_labels.keys()), horizontal=True)
        decision = decision_labels[choice]

        st.caption(
            "Edited values below are applied only when **Save edited fields & approve** "
            "is selected. Original `extraction_runs` history remains immutable."
        )
        e1, e2 = st.columns(2)
        with e1:
            inv_num = st.text_input("invoice_number", value=str(defaults["invoice_number"]))
            inv_date = st.text_input(
                "invoice_date (YYYY-MM-DD)", value=str(defaults["invoice_date"])
            )
            currency = st.text_input("currency", value=str(defaults["currency"]))
            total_amt = st.text_input(
                "total_amount", value=_format_decimal_input(defaults["total_amount"])
            )
        with e2:
            supp_name = st.text_input("supplier_name", value=str(defaults["supplier_name"]))
            supp_bin = st.text_input("supplier_bin_iin", value=str(defaults["supplier_bin_iin"]))
            vat_mode = st.text_input("vat_mode", value=str(defaults["vat_mode"]))
            vat_amt = st.text_input(
                "vat_amount", value=_format_decimal_input(defaults["vat_amount"])
            )

        notes = st.text_area("Review notes", value=str(doc.get("review_notes") or ""))
        submitted = st.form_submit_button("Submit Review", type="primary")

    if not submitted:
        return
    if not reviewer:
        st.error("Set Reviewer Name in the sidebar before submitting a review.")
        return

    overrides: dict[str, Any] | None = None
    if decision == "edited":
        try:
            candidate_pairs: dict[str, Any] = {
                "invoice_number": inv_num.strip() or None,
                "invoice_date": _parse_optional_date(inv_date, "invoice_date"),
                "currency": currency.strip() or None,
                "total_amount": _parse_optional_decimal(total_amt, "total_amount"),
                "supplier_name": supp_name.strip() or None,
                "supplier_bin_iin": supp_bin.strip() or None,
                "vat_mode": vat_mode.strip() or None,
                "vat_amount": _parse_optional_decimal(vat_amt, "vat_amount"),
            }
        except ValueError as exc:
            st.error(str(exc))
            return

        changed: dict[str, Any] = {}
        for key, new_val in candidate_pairs.items():
            old_raw = defaults.get(key)
            old_cmp = "" if old_raw is None else str(old_raw).strip()
            new_cmp = "" if new_val is None else str(new_val).strip()
            if new_val is not None and new_cmp != old_cmp:
                changed[key] = new_val
        if not changed:
            st.error("No changed non-empty fields detected for 'Save edited fields & approve'.")
            return
        overrides = changed

    try:
        with ApiClient(api_url) as client:
            client.submit_review(
                doc_id,
                decision=decision,
                reviewer=reviewer,
                notes=notes.strip() or None,
                overrides=overrides,
            )
    except ApiClientError as exc:
        st.error(f"Review submission failed: {exc.detail}")
        return

    st.success(f"Saved review decision: `{decision}`")
    st.rerun()


def _render_review_tab(api_url: str, reviewer: str) -> None:
    st.subheader("HITL Review Queue")
    f1, f2, f3 = st.columns(3)
    with f1:
        status_f = st.selectbox("status", _STATUS_OPTIONS)
    with f2:
        review_f = st.selectbox("review_status", _REVIEW_STATUS_OPTIONS)
    with f3:
        type_f = st.selectbox("document_type", _DOC_TYPE_OPTIONS)

    try:
        with ApiClient(api_url) as client:
            listing = client.list_documents(
                limit=100,
                status=None if status_f == "(all)" else status_f,
                review_status=None if review_f == "(all)" else review_f,
                document_type=None if type_f == "(all)" else type_f,
            )
    except ApiClientError as exc:
        st.error(f"Could not fetch documents: {exc.detail}")
        return

    items: list[dict[str, Any]] = listing.get("items") or []
    st.caption(f"Showing {len(items)} of {listing.get('total', 0)} document(s).")
    if not items:
        st.info("No documents match the current filters.")
        return

    table_rows = [
        {
            "filename": r.get("filename"),
            "type": r.get("document_type"),
            "status": r.get("status"),
            "review_status": r.get("review_status"),
            "human_decision": r.get("human_review_decision"),
            "total": "" if r.get("total_amount") is None else str(r.get("total_amount")),
            "currency": r.get("currency"),
            "valid": r.get("is_valid"),
        }
        for r in items
    ]
    st.dataframe(table_rows, use_container_width=True, hide_index=True)

    id_list = [r["document_id"] for r in items]
    labels = {
        r["document_id"]: (
            f"{r['filename']} · {r.get('document_type') or '?'} · "
            f"{r.get('review_status') or r['status']}"
        )
        for r in items
    }
    default_id = st.session_state.get("selected_doc_id")
    default_idx = id_list.index(default_id) if default_id in id_list else 0
    selected_id = st.selectbox(
        "Select document to review",
        options=id_list,
        index=default_idx,
        format_func=lambda doc_id: labels[doc_id],
    )
    st.session_state["selected_doc_id"] = selected_id

    try:
        with ApiClient(api_url) as client:
            doc = client.get_document(selected_id)
            report: dict[str, Any] | None = None
            try:
                report = client.get_report(selected_id)
            except ApiClientError as exc:
                if exc.status_code != 409:
                    st.warning(f"Validation report warning: {exc.detail}")
    except ApiClientError as exc:
        st.error(f"Could not load document details: {exc.detail}")
        return

    st.divider()
    col_left, col_right = st.columns([1.15, 1.0])
    with col_left:
        _render_evidence_preview(doc)

    with col_right:
        guardrail = doc.get("guardrail") or {}
        badges = (
            _badge_html("type", doc.get("document_type"))
            + _badge_html("status", doc.get("status"))
            + _badge_html("review", doc.get("review_status"))
            + _badge_html("human", doc.get("human_review_decision"))
        )
        st.markdown(badges, unsafe_allow_html=True)
        st.caption(
            f"Guardrail risk: `{guardrail.get('risk_level')}` | "
            f"PII masked: `{doc.get('pii_counts') or {}}` | "
            f"Reviewed by: `{doc.get('reviewed_by') or '—'}`"
        )
        if doc.get("error_message"):
            st.error(doc["error_message"])
        if doc.get("human_overrides"):
            st.info(f"Active human overrides: `{doc['human_overrides']}`")

        with st.expander("Extracted JSON (immutable model output)", expanded=False):
            st.json(doc.get("extracted") or doc.get("invoice") or {})

        st.markdown("#### KZ Compliance Discrepancy Report")
        if report is not None:
            is_valid = bool((report.get("report") or {}).get("is_valid"))
            if is_valid:
                st.success(report.get("human_readable") or "Valid.")
            else:
                st.warning(report.get("human_readable") or "Discrepancies found.")
        else:
            st.caption("Validation report unavailable for this document status.")

        runs = doc.get("extraction_runs") or []
        if runs:
            with st.expander(f"Extraction Run Telemetry ({len(runs)})", expanded=False):
                run_rows = [
                    {
                        "ver": r.get("run_version"),
                        "current": r.get("is_current"),
                        "model": r.get("model"),
                        "llm_ms": round(float(r.get("latency_ms") or 0.0), 1),
                        "ptok": r.get("prompt_tokens"),
                        "ocr_engine": r.get("ocr_engine"),
                        "ocr_ms": r.get("ocr_latency_ms"),
                        "ocr_conf": r.get("ocr_avg_confidence"),
                    }
                    for r in runs
                ]
                st.dataframe(run_rows, use_container_width=True, hide_index=True)

        _render_review_form(api_url, reviewer, doc)

        with st.expander("Contract Q&A (Grounded RAG)", expanded=False):
            q_text = st.text_input(
                "Ask a question about this document (RU / KK / EN)",
                key=f"qa_q_{selected_id}",
            )
            if st.button("Ask Q&A", key=f"qa_btn_{selected_id}"):
                if len(q_text.strip()) < 3:
                    st.warning("Enter at least 3 characters.")
                else:
                    with st.spinner("Retrieving citations and generating grounded answer..."):
                        try:
                            with ApiClient(api_url) as client:
                                qa = client.ask_document_qa(selected_id, q_text.strip(), top_k=5)
                        except ApiClientError as exc:
                            st.error(f"Q&A failed: {exc.detail}")
                        else:
                            meta = (
                                f"mode=`{qa.get('retrieval_mode')}` · "
                                f"model=`{qa.get('model')}` · "
                                f"verified=`{qa.get('grounding_verified')}` · "
                                f"latency=`{qa.get('latency_ms')} ms`"
                            )
                            st.caption(meta)
                            if qa.get("answered"):
                                st.success(qa.get("answer") or "")
                            else:
                                st.info(qa.get("answer") or "No direct answer found.")
                            for cit in qa.get("citations") or []:
                                heading = cit.get("section_heading")
                                sec = f" · {heading}" if heading else ""
                                p_num = cit["page_number"]
                                c_idx = cit["chunk_index"]
                                st.markdown(
                                    f"- **p. {p_num}** (chunk `{c_idx}`{sec}): "
                                    f"> {cit['quote']}"
                                )


def _render_dashboard_tab(api_url: str) -> None:
    st.subheader("Quality & Operations Dashboard")
    try:
        with ApiClient(api_url) as client:
            summary = client.get_metrics_summary()
    except ApiClientError as exc:
        st.error(f"Could not load metrics summary: {exc.detail}")
        return

    val_rate = summary.get("validation_pass_rate")
    avg_llm = summary.get("avg_llm_latency_ms")
    avg_ocr = summary.get("avg_ocr_latency_ms")

    r1 = st.columns(5)
    r1[0].metric("Total Documents", summary.get("total_documents", 0))
    r1[1].metric("Processed", summary.get("processed_count", 0))
    r1[2].metric("Auto-Accept Rate", f"{summary.get('auto_accept_rate', 0.0) * 100:.1f}%")
    r1[3].metric(
        "Validation Pass Rate",
        "—" if val_rate is None else f"{val_rate * 100:.1f}%",
    )
    r1[4].metric("Human Reviewed", summary.get("human_reviewed_count", 0))

    r2 = st.columns(4)
    r2[0].metric("OCR Applied", summary.get("ocr_applied_count", 0))
    r2[1].metric("Avg LLM Latency", "—" if avg_llm is None else f"{avg_llm / 1000:.2f} s")
    r2[2].metric("Avg OCR Latency", "—" if avg_ocr is None else f"{avg_ocr / 1000:.2f} s")
    r2[3].metric("Est. Cloud Cost", f"${summary.get('total_estimated_cost_usd', 0.0):.5f}")

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### By Review Status")
        data = summary.get("by_review_status") or {}
        if data:
            st.bar_chart(data)
        else:
            st.caption("No data yet.")
        st.markdown("#### By Processing Status")
        data = summary.get("by_status") or {}
        if data:
            st.bar_chart(data)
        else:
            st.caption("No data yet.")

    with c2:
        st.markdown("#### By Document Type")
        data = summary.get("by_document_type") or {}
        if data:
            st.bar_chart(data)
        else:
            st.caption("No data yet.")
        st.markdown("#### By Human Decision")
        data = summary.get("by_human_decision") or {}
        if data:
            st.bar_chart(data)
        else:
            st.caption("No human reviews recorded yet.")

    if _BENCHMARK_CSV.exists():
        with st.expander("Offline 5-Model Local LLM Benchmark Reference (GTX 1650 Ti 4 GiB)"):
            with _BENCHMARK_CSV.open(encoding="utf-8", newline="") as fh:
                rows = list(csv.DictReader(fh))
            if rows:
                st.dataframe(rows, use_container_width=True, hide_index=True)


def main() -> None:
    st.set_page_config(
        page_title="kz-findoc-intelligence — HITL Review & Dashboard",
        layout="wide",
    )
    api_url, reviewer, _ = _render_sidebar()
    tab_upload, tab_review, tab_dash = st.tabs(
        ["Upload & Process", "HITL Review Queue", "Quality & Operations Dashboard"]
    )
    with tab_upload:
        _render_upload_tab(api_url)
    with tab_review:
        _render_review_tab(api_url, reviewer)
    with tab_dash:
        _render_dashboard_tab(api_url)


if __name__ == "__main__":
    main()
