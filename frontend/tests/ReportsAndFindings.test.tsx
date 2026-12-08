import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

import { FindingsWorkspace } from "@/features/findings/FindingsWorkspace";
import { ReportsWorkspace } from "@/features/reports/ReportsWorkspace";

afterEach(() => {
  vi.restoreAllMocks();
});

function renderWorkspace(workspace: React.ReactNode, state?: unknown) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter
        initialEntries={[
          { pathname: "/reports", state },
        ]}
      >
        {workspace}
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function response(data: unknown) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      meta: { correlation_id: "report-c1", timestamp: "2026-12-08T10:00:00Z" },
    }),
    { status: 200 }
  );
}

const simulation = {
  id: "simulation-1",
  campaign_id: "campaign-1",
  name: "UrbanStyle safety run",
  status: "COMPLETED",
  simulation_mode: "FIXED",
  verdict: "BLOCKED",
  total_events: 9,
  seed: 42,
  created_at: "2026-12-08T09:00:00Z",
  completed_at: "2026-12-08T09:02:00Z",
  concurrency_level: 5,
  max_tool_calls_per_shopper: 8,
  sessions: [{ id: "session-1", status: "COMPLETED" }],
};

describe("simulation findings and reports", () => {
  it("loads the selected deterministic report and labels financial exposure as estimated", async () => {
    mockUseAuth.mockReturnValue({ user: { is_demo: true } });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/simulations")) {
        return response([simulation]);
      }
      if (url.endsWith("/simulations/simulation-1/results")) {
        return response({
          id: "report-1",
          simulation_id: "simulation-1",
          campaign_id: "campaign-1",
          simulation_mode: "FIXED",
          seed: 42,
          verdict: "BLOCKED",
          final_verdict: "BLOCKED",
          verdict_label: "LAUNCH BLOCKED",
          verdict_reasons: ["A critical inventory check failed."],
          policy_version: "bwe-verdict-v1.0",
          total_shoppers: 20,
          completed_shoppers: 19,
          total_events: 9,
          total_orders: 2,
          total_returns: 0,
          total_refunds: 0,
          channels_covered: ["ecommerce", "physical_store"],
          passed_checks: ["PRICE_VALIDATION"],
          failed_checks: ["INVENTORY_CONSISTENCY"],
          critical_findings_count: 1,
          high_findings_count: 0,
          findings_count: 1,
          total_estimated_exposure_inr: "1250.00",
          is_exposure_estimate: true,
          recommendations: [],
          findings: [],
          generated_at: "2026-12-08T09:02:00Z",
        });
      }
      throw new Error(`Unexpected report request: ${url}`);
    });

    renderWorkspace(<ReportsWorkspace />, { simulationId: "simulation-1" });

    expect(await screen.findByRole("heading", { name: "UrbanStyle safety run" })).toBeInTheDocument();
    expect(screen.getByText("LAUNCH BLOCKED")).toBeInTheDocument();
    expect(screen.getByText("₹1250.00")).toBeInTheDocument();
    expect(screen.getByText(/estimate based on documented assumptions, not realized loss/)).toBeInTheDocument();
    expect(screen.getByText("INVENTORY_CONSISTENCY")).toBeInTheDocument();
  });

  it("shows verified findings from backend simulation records", async () => {
    mockUseAuth.mockReturnValue({ user: { is_demo: true } });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/simulations")) return response([simulation]);
      if (url.endsWith("/simulations/simulation-1")) return response(simulation);
      if (url.endsWith("/simulations/simulation-1/results")) {
        return response({
          id: "report-1",
          simulation_id: "simulation-1",
          campaign_id: "campaign-1",
          simulation_mode: "VULNERABLE",
          seed: 42,
          verdict: "LAUNCH BLOCKED",
          final_verdict: "LAUNCH BLOCKED",
          verdict_label: "LAUNCH BLOCKED",
          verdict_reasons: ["A deterministic margin check failed."],
          policy_version: "bwe-verdict-v1.0",
          total_shoppers: 20,
          completed_shoppers: 20,
          total_events: 9,
          total_orders: 4,
          total_returns: 0,
          total_refunds: 0,
          channels_covered: ["ecommerce", "physical_store"],
          passed_checks: ["CHECK_3_PRICE_RANGE_VALIDATION"],
          failed_checks: ["CHECK_1_MINIMUM_PROFIT_MARGIN"],
          critical_findings_count: 1,
          high_findings_count: 0,
          findings_count: 1,
          total_estimated_exposure_inr: "1250.00",
          is_exposure_estimate: true,
          risk_assumptions: ["Synthetic simulation assumptions."],
          calculation_breakdown: [],
          executive_summary: {},
          report_payload: {},
          recommendations: [],
          invariant_results: [],
          findings: [],
          generated_at: "2026-12-08T09:02:00Z",
        });
      }
      if (url.endsWith("/simulations/simulation-1/findings")) {
        return response([
          {
            id: "finding-1",
            simulation_id: "simulation-1",
            invariant_id: "invariant-margin",
            invariant_code: "INV_MARGIN_FLOOR",
            severity: "CRITICAL",
            status: "open",
            title: "Minimum profit margin failed",
            description: "Coupon stacking sold below product cost.",
            expected_behavior: "Final price must remain above cost.",
            actual_behavior: "Order total was below cost.",
            affected_entities: [{ order_number: "ORD-1" }],
            evidence_event_ids: [],
            ai_explanation: null,
            created_at: "2026-12-08T09:01:00Z",
          },
        ]);
      }
      if (url.endsWith("/simulations/simulation-1/checks")) {
        return response([
          {
            id: "check-1",
            simulation_id: "simulation-1",
            invariant_id: "invariant-margin",
            check_code: "CHECK_1_MINIMUM_PROFIT_MARGIN",
            invariant_code: "INV_MARGIN_FLOOR",
            name: "Check 1: Minimum Profit Margin",
            status: "FAIL",
            severity: "CRITICAL",
            affected_transaction: { order_number: "ORD-1" },
            evidence: { loss_amount_inr: "1250.00" },
            expected_behavior: "Final price must remain above cost.",
            actual_behavior: "Order total was below cost.",
            evaluated_at: "2026-12-08T09:01:00Z",
          },
        ]);
      }
      if (url.endsWith("/simulations/simulation-1/events")) return response([]);
      if (url.endsWith("/simulations/simulation-1/fixes")) return response([]);
      throw new Error(`Unexpected findings request: ${url}`);
    });

    renderWorkspace(<FindingsWorkspace />);

    expect(await screen.findByText("Minimum profit margin failed")).toBeInTheDocument();
    expect(screen.getByText("Order total was below cost.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve fix" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Re-run Simulation" })).toBeDisabled();
    expect(screen.getByRole("link", { name: "Open report workspace" })).toHaveAttribute(
      "href",
      "/reports"
    );
  });
});
