import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { ScenariosPage } from "@/features/scenarios/ScenariosPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("ScenariosPage", () => {
  it("renders templates, saved scenarios, and expands the 6-gate validation report", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    const sampleScenario = {
      name: "Promotion & Coupon Stacking",
      category: "promotion_discount_stacking",
      description: "Checks whether incompatible promotions stack.",
      required_data_domains: ["product_variants", "inventory", "prices", "promotions"],
      target_invariants: ["INV_PROMO_STACKING", "INV_DISCOUNT_LIMIT"],
      actor_journeys: [
        {
          actor_key: "stacker_1",
          persona_category: "promotion_sensitive",
          persona_id: null,
          channel_type: "online",
          concurrency_group: null,
          steps: [
            {
              step_order: 1,
              command: "checkout",
              channel_type: "online",
              location_code: "ONLINE-WEB",
              parameters: { sku: "SKU-1001" },
              idempotency_key: null,
              preconditions: [],
            },
          ],
        },
      ],
      limits: {
        max_actors: 2,
        max_total_steps: 10,
        max_duration_seconds: 60,
        concurrent_execution: false,
      },
      expected_outcome: "Disallowed promotion stack is blocked.",
    };

    const sampleReport = {
      passed: true,
      checked_config_version_id: null,
      checked_snapshot_id: null,
      extra_metadata: {},
      gates: [
        { gate: "schema_validation", passed: true, messages: ["Schema OK"] },
        { gate: "business_policy_validation", passed: true, messages: ["Policy OK"] },
        { gate: "allowed_action_validation", passed: true, messages: ["Actions OK"] },
        { gate: "resource_limit_validation", passed: true, messages: ["Limits OK"] },
        { gate: "required_data_validation", passed: true, messages: ["Domains OK"] },
        { gate: "invariant_coverage_validation", passed: true, messages: ["Invariants OK"] },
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
            permissions: ["scenarios:read", "scenarios:write", "scenarios:generate"],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/scenarios/templates")) {
        return new Response(
          JSON.stringify([
            {
              category: "promotion_discount_stacking",
              description: "Tests incompatible promotions.",
              template: sampleScenario,
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/snapshots")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/scenarios")) {
        return new Response(
          JSON.stringify([
            {
              id: "sc-1",
              tenant_id: "t-1",
              name: "Saved Stacking Scenario",
              category: "promotion_discount_stacking",
              source_type: "template",
              is_enabled: true,
              active_version_id: "scv-1",
              active_version: {
                id: "scv-1",
                tenant_id: "t-1",
                scenario_id: "sc-1",
                version_number: 1,
                status: "validated",
                scenario_payload: sampleScenario,
                validation_report: sampleReport,
                business_configuration_version_id: null,
                snapshot_id: null,
                provider: "template",
                model_name: null,
                prompt_version: null,
                generation_seed: null,
                content_hash: "hash1",
                created_by_user_id: "u-1",
                created_at: "2026-11-30T10:00:00Z",
              },
              created_at: "2026-11-30T10:00:00Z",
              updated_at: "2026-11-30T10:00:00Z",
            },
          ]),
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
            <ScenariosPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Saved Stacking Scenario")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "6-Gate Report" }));

    await waitFor(() => {
      expect(screen.getByText("schema_validation")).toBeInTheDocument();
      expect(screen.getByText("invariant_coverage_validation")).toBeInTheDocument();
    });
  });
});
