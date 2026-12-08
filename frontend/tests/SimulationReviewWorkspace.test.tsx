import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

import { SimulationReviewWorkspace } from "@/features/simulations/SimulationReviewWorkspace";

const campaignId = "campaign-1";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SimulationReviewWorkspace", () => {
  it("shows pending safety checks and launches only after backend input validation", async () => {
    mockUseAuth.mockReturnValue({
      user: { company_name: "UrbanStyle", is_demo: true, retailer_id: "retailer-1" },
    });
    const calls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      calls.push(url);
      let data: unknown;
      if (url.endsWith("/retailer")) {
        data = {
          id: "retailer-1",
          code: "URBANSTYLE",
          name: "UrbanStyle",
          industry: "Fashion Retail",
          currency: "INR",
          shared_inventory_enabled: true,
          ecommerce_count: 1,
          physical_store_count: 1,
          status: "active",
          created_at: "2026-12-08T10:00:00Z",
          stores: [
            {
              id: "store-web",
              code: "URBANSTYLE-WEB",
              name: "UrbanStyle Demo Store",
              channel_type: "ecommerce",
              city: null,
              state: null,
              country: "IN",
              timezone: "Asia/Kolkata",
              is_active: true,
            },
            {
              id: "store-physical",
              code: "URBANSTYLE-PHYSICAL",
              name: "UrbanStyle Physical Store",
              channel_type: "physical_store",
              city: "Mumbai",
              state: "Maharashtra",
              country: "IN",
              timezone: "Asia/Kolkata",
              is_active: true,
            },
          ],
        };
      } else if (url.includes("/catalog/products?")) {
        data = {
          items: [
            {
              id: "product-1",
              sku: "US-FASH-004",
              name: "Biker Jacket",
              category: "Outerwear",
              description: "",
              cost_price: "5200.00",
              selling_price: "9999.00",
              minimum_margin_percent: "0",
              normal_price_min: "8499.00",
              normal_price_max: "12999.00",
              available_stock: 1,
              total_stock: 1,
              reserved_quantity: 0,
              allocated_quantity: 0,
              safety_buffer: 0,
              online_enabled: true,
              physical_store_enabled: true,
              online_available_quantity: 1,
              physical_store_available_quantity: 1,
              is_active: true,
              created_at: "2026-12-08T10:00:00Z",
              updated_at: "2026-12-08T10:00:00Z",
            },
          ],
          page: 1,
          page_size: 100,
          total_items: 20,
          total_pages: 1,
          categories: ["Outerwear"],
          retailer_name: "UrbanStyle",
          currency: "INR",
          shared_inventory_enabled: true,
          summary: {
            total_products: 20,
            total_stock_units: 400,
            low_stock_products: 2,
            out_of_stock_products: 1,
            inventory_value: "250000.00",
          },
        };
      } else if (url.endsWith("/campaigns")) {
        data = [
          {
            id: campaignId,
            code: "WEEKEND-SALE",
            name: "Weekend Sale",
            description: "30% off selected products plus an additional loyalty coupon.",
            campaign_type: "seasonal_sale",
            status: "draft",
            allow_stacking: true,
            max_discount_pct: "40.00",
            min_margin_floor_pct: "15.00",
            structured_config: {
              campaign_name: "Weekend Sale",
              discount_type: "percentage",
              discount_value: 30,
              eligible_categories: [],
              eligible_product_skus: ["US-FASH-004"],
              applicable_channels: ["ecommerce", "physical_store"],
              minimum_cart_value: null,
              maximum_discount_amount: null,
              allow_loyalty_coupon: true,
              coupon_code: "URBANLOYALTY30",
              coupon_discount_type: "percentage",
              coupon_discount_value: 30,
              coupon_eligibility: "loyalty members",
              coupon_max_uses: null,
              coupon_per_customer_limit: null,
              loyalty_points_enabled: true,
              loyalty_points_earned: 1,
              loyalty_redemption_conditions: "",
              currency: "INR",
              minimum_margin_percent: null,
              inventory_validation: true,
              price_validation: true,
              refund_points_reversal: true,
              channel_restrictions: [],
              customer_eligibility: "",
              promotion_priority: 1,
              rule_combinations: [],
            },
            parser_provider: "manual",
            starts_at: null,
            ends_at: null,
            rules: [],
          },
        ];
      } else if (url.endsWith("/population-configuration")) {
        data = {
          total_shoppers: 20,
          personas: [
            { persona_type: "coupon_stacker", enabled: true, shopper_count: 5, behavior_intensity: "high", preferred_channel: "ecommerce", shopping_objective: null },
            { persona_type: "cross_channel_returner", enabled: true, shopper_count: 5, behavior_intensity: "high", preferred_channel: "omnichannel", shopping_objective: null },
            { persona_type: "flash_buyer", enabled: true, shopper_count: 5, behavior_intensity: "high", preferred_channel: "physical_store", shopping_objective: null },
            { persona_type: "normal_shopper", enabled: true, shopper_count: 5, behavior_intensity: "medium", preferred_channel: "omnichannel", shopping_objective: null },
          ],
          channel_distribution: { ecommerce: 10, physical_store: 10 },
          simulation_settings: {
            max_tool_calls_per_shopper: 8,
            concurrency_level: 5,
            seed: 42,
            reset_sandbox_state: false,
          },
        };
      } else if (url.endsWith("/personas")) {
        data = [];
      } else if (url.endsWith("/shoppers")) {
        data = Array.from({ length: 20 }, (_, index) => ({
          id: `shopper-${index + 1}`,
          persona_id: "persona-1",
          persona_code: "COUPON-STACKER",
          persona_name: "Coupon Stacker",
          persona_type: "coupon_stacker",
          customer_id: `CUST-${index + 1}`,
          handle: `shopper-${index + 1}`,
          display_name: `Shopper ${index + 1}`,
          preferred_channel: "ecommerce",
          profile: {},
          shopping_objective: "Test promotions",
          loyalty_points_balance: 0,
          status: "ready",
        }));
      } else if (url.endsWith("/simulations/review/validate")) {
        data = {
          retailer_name: "UrbanStyle",
          campaign_id: campaignId,
          campaign_name: "Weekend Sale",
          configuration_valid: true,
          errors: [],
          product_count: 20,
          expected_shopper_count: 20,
          active_shopper_count: 20,
          persona_counts: {
            coupon_stacker: 5,
            cross_channel_returner: 5,
            flash_buyer: 5,
            normal_shopper: 5,
          },
          channel_distribution: { ecommerce: 10, physical_store: 10 },
          checked_at: "2026-12-08T10:00:00Z",
        };
      } else if (url.endsWith("/simulations/review/launch")) {
        data = {
          id: "simulation-1",
          campaign_id: campaignId,
          name: "Weekend Sale simulation",
          status: "RUNNING",
          simulation_mode: "VULNERABLE",
          verdict: null,
          total_events: 0,
          created_at: "2026-12-08T10:00:00Z",
          completed_at: null,
          sessions: [],
        };
      } else {
        throw new Error(`Unexpected request: ${url}`);
      }

      return new Response(
        JSON.stringify({
          success: true,
          data,
          meta: { correlation_id: "review-c1", timestamp: "2026-12-08T10:00:00Z" },
        }),
        { status: url.endsWith("/simulations/review/launch") ? 201 : 200 }
      );
    });

    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[`/simulations/review?campaignId=${campaignId}`]}>
          <Routes>
            <Route
              path="/simulations/review"
              element={<SimulationReviewWorkspace />}
            />
            <Route path="/simulations/:simulationId/live" element={<CurrentLocation />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("Your simulation is ready to run.")).toBeInTheDocument();
    expect(screen.getAllByText("Pending Simulation Validation")).toHaveLength(4);
    fireEvent.click(screen.getByRole("button", { name: "Launch Simulation" }));

    expect(await screen.findByTestId("current-location")).toHaveTextContent(
      "/simulations/simulation-1/live"
    );
    const validationCallIndex = calls.findIndex((url) =>
      url.endsWith("/simulations/review/validate")
    );
    const launchCallIndex = calls.findIndex((url) =>
      url.endsWith("/simulations/review/launch")
    );
    expect(validationCallIndex).toBeGreaterThanOrEqual(0);
    expect(launchCallIndex).toBeGreaterThan(validationCallIndex);
  });
});

function CurrentLocation() {
  const location = useLocation();
  return <output data-testid="current-location">{location.pathname}</output>;
}
