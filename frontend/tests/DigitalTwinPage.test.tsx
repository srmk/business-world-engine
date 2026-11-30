import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { DigitalTwinPage } from "@/features/digital-twin/DigitalTwinPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("DigitalTwinPage", () => {
  it("renders twin state, inventory, orders, and transaction traces", async () => {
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
      if (url.endsWith("/digital-twins")) {
        return new Response(
          JSON.stringify([
            {
              id: "tw-1",
              tenant_id: "t-1",
              name: "Q4 Isolated Twin",
              status: "ready",
              snapshot_id: "snap-1",
              business_configuration_version_id: "cfg-1",
              campaign_version_id: null,
              currency: "USD",
              seed: 42,
              baseline_hash: "abcdef1234567890",
              current_state_hash: "1234567890abcdef",
              created_at: "2026-11-30T10:00:00Z",
              updated_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/digital-twins/tw-1/inventory")) {
        return new Response(
          JSON.stringify([
            {
              id: "inv-1",
              sku: "SKU-LAST-1",
              location_code: "NYC-01",
              on_hand: 0,
              reserved: 0,
              allocated: 0,
              safety_stock: 0,
              version: 2,
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/digital-twins/tw-1/orders")) {
        return new Response(
          JSON.stringify([
            {
              id: "ord-1",
              actor_key: "online_shopper",
              channel_code: "ONLINE",
              location_code: "NYC-01",
              currency: "USD",
              subtotal: "100.00",
              discount_total: "0.00",
              loyalty_discount_total: "0.00",
              total: "100.00",
              refunded_total: "0.00",
              points_earned: 100,
              points_redeemed: 0,
              applied_promotions: [],
              applied_coupons: [],
              status: "completed",
              created_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/digital-twins/tw-1/traces")) {
        return new Response(
          JSON.stringify([
            {
              id: "tr-1",
              twin_id: "tw-1",
              run_id: "run-1",
              scenario_id: null,
              actor_key: "pos_shopper",
              channel_code: "POS",
              command_name: "checkout",
              validated_inputs: {},
              state_before: {},
              state_after: {},
              result_status: "rejected",
              error_code: "INSUFFICIENT_STOCK",
              error_message: "Insufficient stock",
              correlation_id: "corr-1",
              causation_id: null,
              entity_refs: {},
              idempotency_key: null,
              created_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/digital-twins/tw-1/audits")) {
        return new Response(
          JSON.stringify([{ id: "aud-1" }]),
          { status: 200 }
        );
      }
      if (url.endsWith("/digital-twins/tw-1/audits/aud-1")) {
        return new Response(
          JSON.stringify({
            id: "aud-1",
            twin_id: "tw-1",
            snapshot_id: "snap-1",
            business_configuration_version_id: "cfg-1",
            policy_version_label: "v1:abcdef",
            overall_status: "FAIL",
            total_invariants: 17,
            passed_count: 15,
            failed_count: 1,
            unverified_count: 0,
            not_applicable_count: 1,
            error_count: 0,
            audited_at: "2026-11-30T10:05:00Z",
            invariant_results: [
              {
                id: "ir-1",
                invariant_id: "INV_SINGLE_UNIT_NO_OVERSELL",
                category: "inventory",
                status: "FAIL",
                severity: "critical",
                expected: "Max 1 unit sold",
                actual: "Detected 1 oversell violation(s).",
                policy_version: "v1:abcdef",
                entity_references: [],
                evidence_references: ["tr-1"],
                evaluated_at: "2026-11-30T10:05:00Z",
              },
            ],
            findings: [
              {
                id: "f-1",
                invariant_result_id: "ir-1",
                invariant_id: "INV_SINGLE_UNIT_NO_OVERSELL",
                category: "inventory",
                severity: "critical",
                finding_status: "open",
                title: "INV_SINGLE_UNIT_NO_OVERSELL: Oversell detected",
                description: "Oversell",
                expected_result: "Max 1 unit sold",
                actual_result: "2 units sold",
                affected_entities: [{ sku: "SKU-LAST-1" }],
                evidence_trace_ids: ["tr-1"],
                reproduction_details: { twin_id: "tw-1" },
                business_configuration_version_id: "cfg-1",
                snapshot_id: "snap-1",
                created_at: "2026-11-30T10:05:00Z",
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
            <DigitalTwinPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getAllByText("Q4 Isolated Twin").length).toBeGreaterThan(0);
      expect(screen.getByText(/SKU-LAST-1 @ NYC-01/)).toBeInTheDocument();
      expect(screen.getByText("online_shopper")).toBeInTheDocument();
      expect(screen.getByText("[INSUFFICIENT_STOCK]")).toBeInTheDocument();
      expect(screen.getByText("Deterministic Invariant Audit (17)")).toBeInTheDocument();
      expect(screen.getByText("INV_SINGLE_UNIT_NO_OVERSELL: Oversell detected")).toBeInTheDocument();
    });
  });
});
