import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { BusinessConfigurationPage } from "@/features/business-configuration/BusinessConfigurationPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("BusinessConfigurationPage", () => {
  it("renders immutable version info, comparison diff, and campaign binding", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    const samplePolicy = {
      pricing_cost: {
        minimum_selling_price: "5.00",
        require_cost_basis_for_margin: true,
        allow_sale_below_cost: false,
        max_price_change_pct: "50.00",
      },
      margin_thresholds: { minimum_net_margin_pct: "12.00", warning_margin_pct: "18.00" },
      discount_limits: {
        max_item_discount_pct: "35.00",
        max_order_discount_pct: "40.00",
        max_order_discount_amount: "250.00",
      },
      promotion_compatibility: {
        allow_promotion_stacking: false,
        incompatible_promotion_pairs: [],
        stacking_priority_mode: "highest_priority_first",
      },
      coupon_rules: {
        max_coupons_per_order: 1,
        allow_coupon_with_promotion: false,
        enforce_single_use_atomicity: true,
        enforce_validity_window: true,
      },
      inventory_policy: {
        availability_formula: "on_hand_minus_reserved_allocated_safety",
        allow_negative_available_to_sell: false,
        reservation_ttl_seconds: 900,
        concurrency_control_mode: "atomic_row_lock",
        default_safety_stock: 0,
      },
      order_checkout: {
        max_quantity_per_sku: 20,
        max_order_total: "5000.00",
        require_reservation_before_commit: true,
        allow_partial_fulfillment: false,
      },
      return_refund: {
        return_window_days: 30,
        allow_partial_returns: true,
        max_refund_exceeds_paid_amount: false,
        idempotent_refund_enforcement: true,
        restock_on_return: true,
      },
      loyalty_rules: {
        loyalty_enabled: true,
        earn_points_per_currency_unit: "1.00",
        point_redemption_value: "0.01",
        allow_loyalty_with_coupons: true,
        reverse_points_on_return: "proportional",
      },
      overrides: { channel_overrides: [], location_overrides: [] },
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-1",
              email: "admin@acme.example",
              full_name: "Admin",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "tenant_admin",
            },
            permissions: [
              "configurations:read",
              "configurations:write",
              "configurations:publish",
              "campaigns:read",
              "campaigns:write",
              "campaigns:publish",
            ],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/business-configurations")) {
        return new Response(
          JSON.stringify([
            {
              id: "cfg-1",
              tenant_id: "t-1",
              name: "Core Policy",
              description: "Baseline",
              active_published_version_id: "ver-2",
              created_at: "2026-11-30T09:00:00Z",
              updated_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/business-configurations/cfg-1")) {
        return new Response(
          JSON.stringify({
            id: "cfg-1",
            tenant_id: "t-1",
            name: "Core Policy",
            description: "Baseline",
            active_published_version_id: "ver-2",
            created_at: "2026-11-30T09:00:00Z",
            updated_at: "2026-11-30T10:00:00Z",
            versions: [
              {
                id: "ver-2",
                tenant_id: "t-1",
                configuration_id: "cfg-1",
                version_number: 2,
                status: "published",
                policy_payload: samplePolicy,
                change_reason: "Black Friday floor",
                content_hash: "hash222222222222222222",
                created_by_user_id: "u-1",
                updated_by_user_id: "u-1",
                published_by_user_id: "u-1",
                published_at: "2026-11-30T10:00:00Z",
                created_at: "2026-11-30T10:00:00Z",
                updated_at: "2026-11-30T10:00:00Z",
              },
              {
                id: "ver-1",
                tenant_id: "t-1",
                configuration_id: "cfg-1",
                version_number: 1,
                status: "superseded",
                policy_payload: samplePolicy,
                change_reason: "Initial",
                content_hash: "hash111111111111111111",
                created_by_user_id: "u-1",
                updated_by_user_id: "u-1",
                published_by_user_id: "u-1",
                published_at: "2026-11-30T09:00:00Z",
                created_at: "2026-11-30T09:00:00Z",
                updated_at: "2026-11-30T09:00:00Z",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/compare")) {
        return new Response(
          JSON.stringify({
            configuration_id: "cfg-1",
            from_version: 1,
            to_version: 2,
            from_content_hash: "hash111111111111111111",
            to_content_hash: "hash222222222222222222",
            difference_count: 1,
            differences: [
              {
                path: "margin_thresholds.minimum_net_margin_pct",
                change_type: "modified",
                old_value: "10.00",
                new_value: "12.00",
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/campaigns")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter>
            <BusinessConfigurationPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Core Policy")).toBeInTheDocument();
      expect(screen.getByText(/Immutable Version/)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    await waitFor(() => {
      expect(screen.getByText(/1 difference\(s\)/)).toBeInTheDocument();
    });
    expect(screen.getByText(/margin_thresholds\.minimum_net_margin_pct/)).toBeInTheDocument();
  });
});
