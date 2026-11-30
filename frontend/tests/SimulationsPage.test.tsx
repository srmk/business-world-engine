import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { SimulationsPage } from "@/features/simulations/SimulationsPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("SimulationsPage", () => {
  it("renders campaign simulation progress, operational controls, and event timeline", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-1",
              email: "ops@acme.example",
              full_name: "Ops",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "retail_operator",
            },
            permissions: ["simulations:read", "simulations:write", "simulations:execute"],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/simulations")) {
        return new Response(
          JSON.stringify([
            {
              id: "run-1",
              tenant_id: "t-1",
              simulation_configuration_id: "scfg-1",
              campaign_version_id: "cv-1",
              snapshot_id: "snap-1",
              business_configuration_version_id: "cfg-1",
              twin_id: "tw-1",
              audit_run_id: null,
              status: "paused",
              seed: 42,
              concurrency_level: 2,
              total_journeys: 4,
              active_journeys: 0,
              completed_journeys: 2,
              failed_journeys: 0,
              transaction_count: 6,
              succeeded_transactions: 4,
              rejected_transactions: 2,
              invariant_passed_count: 0,
              invariant_failed_count: 0,
              invariant_unverified_count: 0,
              findings_by_severity: { critical: 1 },
              worker_id: "worker-1",
              retry_count: 0,
              max_retries: 2,
              last_error: null,
              idempotency_key: null,
              started_at: "2026-11-30T10:00:00Z",
              completed_at: null,
              created_at: "2026-11-30T10:00:00Z",
              updated_at: "2026-11-30T10:02:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/simulations/run-1")) {
        return new Response(
          JSON.stringify({
            id: "run-1",
            tenant_id: "t-1",
            simulation_configuration_id: "scfg-1",
            campaign_version_id: "cv-1",
            snapshot_id: "snap-1",
            business_configuration_version_id: "cfg-1",
            twin_id: "tw-1",
            audit_run_id: null,
            status: "paused",
            seed: 42,
            concurrency_level: 2,
            total_journeys: 4,
            active_journeys: 0,
            completed_journeys: 2,
            failed_journeys: 0,
            transaction_count: 6,
            succeeded_transactions: 4,
            rejected_transactions: 2,
            invariant_passed_count: 0,
            invariant_failed_count: 0,
            invariant_unverified_count: 0,
            findings_by_severity: { critical: 1 },
            worker_id: "worker-1",
            retry_count: 0,
            max_retries: 2,
            last_error: null,
            idempotency_key: null,
            started_at: "2026-11-30T10:00:00Z",
            completed_at: null,
            created_at: "2026-11-30T10:00:00Z",
            updated_at: "2026-11-30T10:02:00Z",
            configuration: {
              id: "scfg-1",
              name: "Black Friday Dry Run",
              campaign_version_id: "cv-1",
              snapshot_id: "snap-1",
              business_configuration_version_id: "cfg-1",
              channel_codes: ["ONLINE"],
              location_codes: ["NYC-01"],
              persona_ids: ["p-1"],
              scenario_ids: ["sc-1"],
              journey_count: 4,
              concurrency_level: 2,
              max_total_steps: 100,
              max_duration_seconds: 180,
              seed: 42,
              created_at: "2026-11-30T10:00:00Z",
            },
            actors: [],
            events: [
              {
                id: "ev-1",
                simulation_run_id: "run-1",
                event_type: "simulation.paused",
                status: "paused",
                message: "Simulation paused cleanly at checkpoint.",
                payload: {},
                correlation_id: "corr-1",
                created_at: "2026-11-30T10:02:00Z",
              },
            ],
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter>
            <SimulationsPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Black Friday Dry Run")).toBeInTheDocument();
      expect(screen.getByText("50% (2/4 journeys)")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Resume" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();
      expect(screen.getByText("simulation.paused")).toBeInTheDocument();
    });
  });
});
