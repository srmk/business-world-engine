import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { FindingsReadinessPage } from "@/features/findings/FindingsReadinessPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("FindingsReadinessPage", () => {
  it("renders readiness decision, financial exposure disclaimer, AI explanation, and history", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    const sampleFinding = {
      id: "f-1",
      tenant_id: "t-1",
      audit_run_id: "aud-1",
      invariant_result_id: "ir-1",
      twin_id: "tw-1",
      simulation_run_id: "run-1",
      campaign_version_id: "cv-1",
      invariant_id: "INV_SINGLE_UNIT_NO_OVERSELL",
      category: "inventory",
      severity: "critical",
      finding_status: "open",
      novelty_label: "NEW_FOR_TENANT",
      fingerprint: "fp-1",
      title: "INV_SINGLE_UNIT_NO_OVERSELL: Shared unit oversold",
      description: "Oversell",
      expected_result: "Max 1 unit sold",
      actual_result: "2 units sold",
      affected_entities: [{ sku: "SKU-RACE-1" }],
      evidence_trace_ids: ["tr-1"],
      reproduction_details: { twin_id: "tw-1" },
      business_configuration_version_id: "cfg-1",
      snapshot_id: "snap-1",
      financial_exposure: {
        is_estimate: true,
        disclaimer: "Estimated simulated exposure only; not actual realized financial loss.",
        currency: "USD",
        estimated_amount: "100.00",
        formula: "affected_oversell_events * unit_selling_price",
        affected_transaction_count: 1,
        unit_price_or_margin_basis: "100.00",
        time_horizon: "Simulated test window only (non-extrapolated)",
        uncertainty: "low",
        assumptions: ["Simulated only"],
      },
      ai_explanation: {
        ai_assisted: true,
        invariant_status_immutable: true,
        provider: "deterministic_fixture",
        model_name: "root-cause-fixture-v1",
        prompt_version: "1.0.0",
        summary: "Concurrency gap caused double allocation.",
        confirmed_facts: ["Two orders consumed 1 unit."],
        hypotheses: ["Row lock mode may be disabled."],
        cited_trace_ids: ["tr-1"],
        remediation_options: ["Enable atomic_row_lock."],
      },
      resolution_note: null,
      resolved_at: null,
      created_at: "2026-11-30T10:00:00Z",
      evidence_timeline: [],
      history: [
        {
          id: "h-1",
          finding_id: "f-1",
          simulation_run_id: "run-1",
          audit_run_id: "aud-1",
          event_type: "detected",
          previous_status: null,
          new_status: "open",
          note: "Detected (NEW_FOR_TENANT)",
          created_at: "2026-11-30T10:00:00Z",
        },
      ],
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-1",
              email: "qa@acme.example",
              full_name: "QA",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "qa_analyst",
            },
            permissions: [
              "findings:read",
              "findings:write",
              "readiness:read",
              "readiness:evaluate",
            ],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/readiness")) {
        return new Response(
          JSON.stringify([
            {
              id: "rd-1",
              tenant_id: "t-1",
              simulation_run_id: "run-1",
              campaign_version_id: "cv-1",
              snapshot_id: "snap-1",
              business_configuration_version_id: "cfg-1",
              decision: "BLOCKED",
              policy_version: "v1:abcdef",
              blocking_finding_ids: ["f-1"],
              inconclusive_reasons: [],
              coverage_summary: {},
              data_quality_summary: {},
              financial_exposure_summary: {
                currency: "USD",
                total_estimated_exposure: "100.00",
              },
              assessed_at: "2026-11-30T10:05:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/findings/f-1")) {
        return new Response(JSON.stringify(sampleFinding), { status: 200 });
      }
      if (url.includes("/findings")) {
        return new Response(JSON.stringify([sampleFinding]), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter>
            <FindingsReadinessPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getAllByText("BLOCKED").length).toBeGreaterThan(0);
      expect(screen.getByText("Concurrency gap caused double allocation.")).toBeInTheDocument();
      expect(screen.getByText("Two orders consumed 1 unit.")).toBeInTheDocument();
      expect(screen.getAllByText(/Estimated simulated exposure only/i).length).toBeGreaterThan(0);
    });
  });
});
