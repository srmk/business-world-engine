"""Deterministic PDF and CSV exporters driven strictly by persisted report payloads."""

import csv
import io
from typing import Any

from backend.app.modules.reports.pdf_writer import render_lines_to_pdf


def _safe_csv_cell(val: object) -> str:
    text = "" if val is None else str(val)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def export_report_to_csv(title: str, payload: dict[str, Any]) -> bytes:
    """Serialize all major report sections to a formula-safe CSV byte buffer."""
    buf = io.StringIO()
    writer = csv.writer(buf)

    exec_sum = payload.get("executive_summary", {})
    readiness = payload.get("readiness_decision", {})
    versions = payload.get("snapshot_and_configuration_versions", {})
    coverage = payload.get("test_coverage_and_limitations", {})
    exposure = payload.get("estimated_exposure_with_assumptions", {})

    writer.writerow(["SECTION", "KEY", "VALUE", "DETAILS"])
    writer.writerow(["EXECUTIVE_SUMMARY", "title", _safe_csv_cell(title), ""])
    writer.writerow(
        [
            "EXECUTIVE_SUMMARY",
            "campaign_name",
            _safe_csv_cell(exec_sum.get("campaign_name")),
            _safe_csv_cell(exec_sum.get("decision")),
        ]
    )
    writer.writerow(
        [
            "EXECUTIVE_SUMMARY",
            "simulation_run_id",
            _safe_csv_cell(exec_sum.get("simulation_run_id")),
            _safe_csv_cell(exec_sum.get("verdict")),
        ]
    )
    writer.writerow(
        [
            "VERSIONS",
            "snapshot_name",
            _safe_csv_cell(versions.get("snapshot_name")),
            _safe_csv_cell(versions.get("snapshot_status")),
        ]
    )
    writer.writerow(
        [
            "READINESS",
            "decision",
            _safe_csv_cell(readiness.get("decision")),
            _safe_csv_cell("; ".join(readiness.get("inconclusive_reasons", []))),
        ]
    )
    writer.writerow(
        [
            "VERSIONS",
            "snapshot_id",
            _safe_csv_cell(versions.get("snapshot_id")),
            _safe_csv_cell(versions.get("snapshot_content_hash")),
        ]
    )
    writer.writerow(
        [
            "VERSIONS",
            "business_configuration_version_id",
            _safe_csv_cell(versions.get("business_configuration_version_id")),
            _safe_csv_cell(versions.get("business_configuration_hash")),
        ]
    )
    writer.writerow(
        [
            "COVERAGE",
            "journeys_and_transactions",
            _safe_csv_cell(
                f"{coverage.get('completed_journeys', 0)}/{coverage.get('total_journeys', 0)}"
            ),
            _safe_csv_cell(f"tx={coverage.get('transaction_count', 0)}"),
        ]
    )
    writer.writerow(
        [
            "ESTIMATED_EXPOSURE",
            "total_estimated_exposure",
            _safe_csv_cell(
                f"{exposure.get('currency', 'USD')} "
                f"{exposure.get('total_estimated_exposure', '0.00')}"
            ),
            _safe_csv_cell(exposure.get("disclaimer")),
        ]
    )

    writer.writerow([])
    writer.writerow(
        [
            "FINDING_ID",
            "INVARIANT_ID",
            "SEVERITY",
            "STATUS",
            "NOVELTY",
            "TITLE",
            "EXPECTED",
            "ACTUAL",
            "ESTIMATED_EXPOSURE",
            "FORMULA",
        ]
    )
    for f in payload.get("confirmed_findings", []):
        exp = f.get("financial_exposure") or {}
        writer.writerow(
            [
                _safe_csv_cell(f.get("id")),
                _safe_csv_cell(f.get("invariant_id")),
                _safe_csv_cell(f.get("severity")),
                _safe_csv_cell(f.get("finding_status")),
                _safe_csv_cell(f.get("novelty_label")),
                _safe_csv_cell(f.get("title")),
                _safe_csv_cell(f.get("expected_result")),
                _safe_csv_cell(f.get("actual_result")),
                _safe_csv_cell(exp.get("estimated_amount", "N/A")),
                _safe_csv_cell(exp.get("formula", "")),
            ]
        )

    writer.writerow([])
    writer.writerow(["ACTOR_KEY", "CHANNEL", "LOCATION", "STATUS", "STEPS_DONE", "TOTAL_STEPS"])
    for actor in payload.get("scenario_execution_results", []):
        writer.writerow(
            [
                _safe_csv_cell(actor.get("actor_key")),
                _safe_csv_cell(actor.get("channel_type")),
                _safe_csv_cell(actor.get("location_code")),
                _safe_csv_cell(actor.get("status")),
                _safe_csv_cell(actor.get("steps_completed")),
                _safe_csv_cell(actor.get("total_steps")),
            ]
        )

    writer.writerow([])
    writer.writerow(["RETEST_HISTORY_ID", "FINDING_ID", "EVENT_TYPE", "NEW_STATUS", "NOTE"])
    for hist in payload.get("retest_history", []):
        writer.writerow(
            [
                _safe_csv_cell(hist.get("id")),
                _safe_csv_cell(hist.get("finding_id")),
                _safe_csv_cell(hist.get("event_type")),
                _safe_csv_cell(hist.get("new_status")),
                _safe_csv_cell(hist.get("note")),
            ]
        )

    return buf.getvalue().encode("utf-8")


def export_report_to_pdf(title: str, payload: dict[str, Any]) -> bytes:
    """Format all 11 persisted report sections into a multi-page PDF document."""
    exec_sum = payload.get("executive_summary", {})
    readiness = payload.get("readiness_decision", {})
    versions = payload.get("snapshot_and_configuration_versions", {})
    coverage = payload.get("test_coverage_and_limitations", {})
    findings = payload.get("confirmed_findings", [])
    traces = payload.get("evidence_and_transaction_traces", [])
    ai_notes = payload.get("ai_root_cause_explanations", [])
    exposure = payload.get("estimated_exposure_with_assumptions", {})
    actions = payload.get("recommended_corrective_actions", [])
    retests = payload.get("retest_history", [])
    actors = payload.get("scenario_execution_results", [])

    lines: list[str] = [
        f"Business World Engine - Verification Report: {title}",
        f"Generated At: {payload.get('generated_at', '')}",
        "",
        "## 1. Executive Summary",
        (
            f"Campaign: {exec_sum.get('campaign_name', 'N/A')} | "
            f"Run ID: {exec_sum.get('simulation_run_id')}"
        ),
        f"Run Status: {exec_sum.get('run_status')} | Verdict: {exec_sum.get('verdict')}",
        (
            f"Journeys: {exec_sum.get('completed_journeys', 0)}/"
            f"{exec_sum.get('total_journeys', 0)} | "
            f"Transactions: {exec_sum.get('transaction_count', 0)}"
        ),
        "",
        "## 2. Readiness Decision & Explanation",
        (
            f"Decision: {readiness.get('decision', 'NOT_EVALUATED')} "
            f"(Policy {readiness.get('policy_version', 'N/A')})"
        ),
        f"Blocking Findings: {len(readiness.get('blocking_finding_ids', []))}",
    ]
    for r in readiness.get("inconclusive_reasons", []):
        lines.append(f"  - Inconclusive Reason: {r}")

    lines.extend(
        [
            "",
            "## 3. Snapshot & Configuration Versions",
            (
                f"Snapshot: {versions.get('snapshot_id')} "
                f"(Status: {versions.get('snapshot_status')}, "
                f"Hash: {versions.get('snapshot_content_hash', '')[:16]})"
            ),
            (
                f"Config Version: {versions.get('business_configuration_version_id')} "
                f"(Hash: {versions.get('business_configuration_hash', '')[:16]})"
            ),
            (
                f"Campaign Version: {versions.get('campaign_version_id')} "
                f"(Hash: {versions.get('campaign_version_hash', '')[:16]})"
            ),
            "",
            "## 4. Test Coverage & Limitations",
            f"Channels Configured: {', '.join(coverage.get('configured_channels', []))}",
            f"Missing Channels: {', '.join(coverage.get('missing_channels', [])) or 'None'}",
            (
                f"Invariants Passed: {coverage.get('invariant_passed_count', 0)}, "
                f"Failed: {coverage.get('invariant_failed_count', 0)}, "
                f"Unverified: {coverage.get('invariant_unverified_count', 0)}"
            ),
            f"Limitations: {'; '.join(coverage.get('limitations', [])) or 'None noted'}",
            "",
            f"## 5. Scenario Execution Results ({len(actors)} actors)",
        ]
    )
    for a in actors[:25]:
        lines.append(
            f"  - {a.get('actor_key')} [{a.get('channel_type')}] -> {a.get('status')} "
            f"({a.get('steps_completed')}/{a.get('total_steps')} steps)"
        )

    lines.extend(["", f"## 6. Confirmed Findings ({len(findings)})"])
    if not findings:
        lines.append("  No confirmed invariant violations recorded.")
    for f in findings:
        lines.append(
            f"  - [{f.get('severity', '').upper()}] {f.get('title')} "
            f"({f.get('finding_status')}, {f.get('novelty_label')})"
        )
        lines.append(f"    Expected: {f.get('expected_result')}")
        lines.append(f"    Actual: {f.get('actual_result')}")

    lines.extend(["", f"## 7. Evidence & Transaction Traces ({len(traces)} shown)"])
    for tr in traces[:25]:
        lines.append(
            f"  - Trace {tr.get('id')} | {tr.get('command_name')} by {tr.get('actor_key')} "
            f"[{tr.get('channel_code')}] -> {tr.get('result_status')} {tr.get('error_code') or ''}"
        )

    lines.extend(["", f"## 8. AI-Assisted Root-Cause Explanations ({len(ai_notes)})"])
    if not ai_notes:
        lines.append("  No AI explanations attached.")
    for note in ai_notes:
        lines.append(
            f"  - Finding {note.get('finding_id')} "
            f"({note.get('provider')}/{note.get('model_name')}): {note.get('summary')}"
        )

    lines.extend(
        [
            "",
            "## 9. Estimated Exposure & Assumptions (Estimate Only)",
            f"Disclaimer: {exposure.get('disclaimer')}",
            (
                f"Total Estimated Exposure: {exposure.get('currency', 'USD')} "
                f"{exposure.get('total_estimated_exposure', '0.00')}"
            ),
            f"Time Horizon: {exposure.get('time_horizon', 'Simulated window only')}",
            "",
            "## 10. Recommended Corrective Actions",
        ]
    )
    for act in actions:
        lines.append(f"  - {act}")

    lines.extend(["", f"## 11. Retest & Status History ({len(retests)})"])
    if not retests:
        lines.append("  No retest or status transitions recorded.")
    for rh in retests[:30]:
        lines.append(
            f"  - {rh.get('event_type')} | Finding {rh.get('finding_id')} -> "
            f"{rh.get('new_status')}: {rh.get('note')}"
        )

    return render_lines_to_pdf(lines)
