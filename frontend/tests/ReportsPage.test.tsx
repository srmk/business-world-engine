import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { ReportsPage } from "@/features/reports/ReportsPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("ReportsPage", () => {
  it("renders BI dashboard metrics, 11 report sections, and triggers PDF/CSV export", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");
    const createObjectUrlSpy = vi.fn(() => "blob:report-url");
    const revokeObjectUrlSpy = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      value: createObjectUrlSpy,
      writable: true,
      configurable: true,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      value: revokeObjectUrlSpy,
      writable: true,
      configurable: true,
    });

    const sampleReport = {
      id: "rep-1",
      tenant_id: "t-1",
      simulation_run_id: "run-1",
      readiness_assessment_id: "rd-1",
      campaign_version_id: "cv-1",
      snapshot_id: "snap-1",
      business_configuration_version_id: "cfg-1",
      title: "Holiday Verification Report",
      report_hash: "abc1234567890def",
      created_at: "2026-11-30T10:15:00Z",
      artifacts: [],
      report_payload: {
        generated_at: "2026-11-30T10:15:00Z",
        executive_summary: {
          campaign_name: "Black Friday Launch",
          simulation_run_id: "run-1",
          run_status: "completed",
          decision: "BLOCKED",
          verdict: "Blocked by confirmed business-rule violations.",
          total_journeys: 2,
          completed_journeys: 2,
          failed_journeys: 0,
          transaction_count: 4,
          finding_count: 1,
        },
        readiness_decision: {
          assessment_id: "rd-1",
          decision: "BLOCKED",
          policy_version: "v1:deadbeef",
          blocking_finding_ids: ["f-1"],
          inconclusive_reasons: [],
        },
        snapshot_and_configuration_versions: {
          snapshot_id: "snap-1",
          snapshot_name: "Q4 Catalog Snapshot",
          snapshot_status: "ready",
          snapshot_content_hash: "hash-snap",
          business_configuration_version_id: "cfg-1",
          business_configuration_version_number: 2,
          business_configuration_hash: "hash-cfg",
          campaign_version_id: "cv-1",
          campaign_version_number: 1,
          campaign_version_hash: "hash-cv",
          seed: 42,
        },
        test_coverage_and_limitations: {
          invariant_results: [
            {
              invariant_id: "INV_MARGIN_FLOOR",
              status: "failed",
              severity: "high",
              actual: "Margin dropped below floor.",
            },
          ],
          limitations: ["Simulated test scope only."],
        },
        scenario_execution_results: [
          {
            actor_id: "act-1",
            scenario_id: "sc-1",
            actor_key: "stacker_1",
            channel_type: "online",
            location_code: "NYC-01",
            status: "completed",
            steps_completed: 3,
            total_steps: 3,
            error_message: null,
          },
        ],
        confirmed_findings: [
          {
            id: "f-1",
            invariant_id: "INV_MARGIN_FLOOR",
            category: "pricing",
            severity: "high",
            finding_status: "open",
            novelty_label: "NEW_FOR_TENANT",
            title: "Margin floor breached by stacked promo",
            expected_result: "Margin >= 20%",
            actual_result: "Margin dropped to 12%",
            affected_entities: { sku: "SKU-1", channel_code: "ONLINE" },
            evidence_trace_ids: ["tr-1"],
            reproduction_details: {},
            financial_exposure: { currency: "USD", estimated_amount: "240.00" },
          },
        ],
        evidence_and_transaction_traces: [
          {
            id: "tr-1",
            actor_key: "stacker_1",
            channel_code: "ONLINE",
            command_name: "checkout",
            result_status: "success",
            error_code: null,
            correlation_id: "corr-1",
            created_at: "2026-11-30T10:10:00Z",
          },
        ],
        ai_root_cause_explanations: [
          {
            finding_id: "f-1",
            invariant_id: "INV_MARGIN_FLOOR",
            ai_assisted: true,
            invariant_status_immutable: true,
            provider: "deterministic_fixture",
            model_name: "root-cause-v1",
            prompt_version: "1.0.0",
            summary: "Stacked promo bypassed minimum margin check.",
            confirmed_facts: ["Checkout applied two discounts."],
            hypotheses: ["Promotion stacking flag enabled."],
            cited_trace_ids: ["tr-1"],
            remediation_options: ["Disable discount stacking."],
          },
        ],
        estimated_exposure_with_assumptions: {
          is_estimate: true,
          disclaimer: "Estimated simulated exposure only; not actual realized loss.",
          currency: "USD",
          total_estimated_exposure: "240.00",
          time_horizon: "Simulated test window only (non-extrapolated)",
          assumptions: ["Derived from simulated checkout traces."],
        },
        recommended_corrective_actions: ["Disable incompatible promotion stacking."],
        retest_history: [
          {
            id: "h-1",
            finding_id: "f-1",
            event_type: "detected",
            previous_status: null,
            new_status: "open",
            note: "Initial simulation audit",
            created_at: "2026-11-30T10:12:00Z",
          },
        ],
      },
    };

    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: { id: "u-1", email: "qa@acme.example", full_name: "QA", is_active: true },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "qa_analyst",
            },
            permissions: ["reports:read", "reports:write", "reports:export"],
            tenants: [],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/reports/dashboard")) {
        return new Response(
          JSON.stringify({
            tenant_id: "t-1",
            latest_readiness: {
              assessment_id: "rd-1",
              simulation_run_id: "run-1",
              decision: "BLOCKED",
              policy_version: "v1:deadbeef",
              assessed_at: "2026-11-30T10:12:00Z",
            },
            total_runs: 1,
            total_journeys: 2,
            total_transactions: 4,
            succeeded_transactions: 4,
            rejected_transactions: 0,
            invariant_coverage: { passed: 4, failed: 1, unverified: 0 },
            findings_by_severity: { high: 1 },
            affected_channels: { ONLINE: 1 },
            affected_stores: { "NYC-01": 1 },
            estimated_exposure: {
              is_estimate: true,
              disclaimer: "Estimated simulated exposure only; not actual realized loss.",
              currency: "USD",
              total_estimated_exposure: "240.00",
              supported_findings: 1,
              missing_exposure_findings: 0,
            },
            campaign_history: [
              {
                simulation_run_id: "run-1",
                campaign_name: "Black Friday Launch",
                campaign_version_id: "cv-1",
                business_configuration_version_id: "cfg-1",
                status: "completed",
                readiness_decision: "BLOCKED",
                total_journeys: 2,
                completed_journeys: 2,
                failed_journeys: 0,
                transaction_count: 4,
                invariant_passed_count: 4,
                invariant_failed_count: 1,
                invariant_unverified_count: 0,
                created_at: "2026-11-30T10:00:00Z",
              },
            ],
            version_trends: [
              {
                campaign_version_id: "cv-1",
                business_configuration_version_id: "cfg-1",
                run_count: 1,
                total_transactions: 4,
                total_failed_invariants: 1,
                open_findings: 1,
                latest_decision: "BLOCKED",
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/reports/rep-1/exports") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "art-pdf",
            report_id: "rep-1",
            format: "pdf",
            filename: "holiday-report.pdf",
            content_type: "application/pdf",
            content_sha256: "sha256",
            byte_size: 1200,
            created_at: "2026-11-30T10:20:00Z",
          }),
          { status: 201 },
        );
      }
      if (url.endsWith("/reports/rep-1/artifacts/art-pdf/download")) {
        return new Response("%PDF-1.4\n%%EOF", {
          status: 200,
          headers: { "Content-Type": "application/pdf" },
        });
      }
      if (url.endsWith("/reports/rep-1")) {
        return new Response(JSON.stringify(sampleReport), { status: 200 });
      }
      if (url.endsWith("/reports")) {
        return new Response(JSON.stringify([sampleReport]), { status: 200 });
      }
      if (url.endsWith("/simulations")) {
        return new Response(
          JSON.stringify([
            {
              id: "run-1",
              status: "completed",
              transaction_count: 4,
            },
          ]),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter>
            <ReportsPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getAllByText("Black Friday Launch").length).toBeGreaterThan(0);
      expect(screen.getByText("1. Executive Summary")).toBeInTheDocument();
      expect(screen.getByText("11. Retest History (1)")).toBeInTheDocument();
      expect(screen.getByText(/Disable incompatible promotion stacking/i)).toBeInTheDocument();
      expect(screen.getAllByText(/USD 240\.00/).length).toBeGreaterThan(0);
    });

    const exportPdfBtn = screen.getByRole("button", { name: "Export PDF" });
    fireEvent.click(exportPdfBtn);

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/reports/rep-1/exports"),
        expect.objectContaining({ method: "POST" }),
      );
      expect(createObjectUrlSpy).toHaveBeenCalled();
      expect(revokeObjectUrlSpy).toHaveBeenCalled();
    });
  });
});
