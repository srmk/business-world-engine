import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CampaignsPage } from "@/pages/CampaignsPage";

afterEach(() => {
  vi.restoreAllMocks();
});

function renderCampaigns() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <CampaignsPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

function jsonResponse(data: unknown, correlationId = "c1") {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      meta: { correlation_id: correlationId, timestamp: "2026-12-08T00:00:00Z" },
    }),
    { status: 200 }
  );
}

const SAMPLE_RETAILER = {
  id: "ret-1",
  code: "URBANSTYLE",
  name: "UrbanStyle",
  industry: "Fashion retail",
  currency: "INR",
  shared_inventory_enabled: true,
  ecommerce_count: 1,
  physical_store_count: 1,
  status: "active",
  created_at: "2026-12-08T00:00:00Z",
  stores: [
    {
      id: "st-1",
      code: "URBANSTYLE_WEB",
      name: "UrbanStyle.in Ecommerce Website",
      channel_type: "ecommerce",
      city: "Bengaluru",
      state: "Karnataka",
      country: "IN",
      timezone: "Asia/Kolkata",
      is_active: true,
    },
    {
      id: "st-2",
      code: "URBANSTYLE_BLR_STORE",
      name: "UrbanStyle Indiranagar Flagship Store",
      channel_type: "physical_store",
      city: "Bengaluru",
      state: "Karnataka",
      country: "IN",
      timezone: "Asia/Kolkata",
      is_active: true,
    },
  ],
};

describe("CampaignsPage", () => {
  it("renders UrbanStyle retailer, shared inventory, and product catalog from backend API", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/retailer")) {
        return jsonResponse(SAMPLE_RETAILER, "c1");
      }
      if (url.endsWith("/products")) {
        return jsonResponse(
          [
            {
              id: "prod-1",
              sku: "US-FASH-001",
              name: "Selvedge Slim-Fit Indigo Jeans",
              category: "Denim",
              description: "Stretch selvedge denim",
              cost_price: "1150.00",
              normal_selling_price: "2999.00",
              minimum_permitted_price: "1799.00",
              maximum_permitted_price: "3499.00",
              current_selling_price: "2499.00",
              available_inventory: 85,
              loyalty_eligible: true,
              is_active: true,
            },
          ],
          "c2"
        );
      }
      if (url.endsWith("/inventory")) {
        return jsonResponse(
          [
            {
              id: "inv-1",
              product_id: "prod-1",
              sku: "US-FASH-001",
              product_name: "Selvedge Slim-Fit Indigo Jeans",
              category: "Denim",
              channel_scope: "shared_omnichannel",
              is_shared_pool: true,
              online_enabled: true,
              physical_store_enabled: true,
              total_quantity: 85,
              reserved_quantity: 0,
              allocated_quantity: 0,
              safety_buffer: 5,
              available_quantity: 85,
              updated_at: "2026-12-08T00:00:00Z",
            },
          ],
          "c3"
        );
      }
      return jsonResponse(
        [
          {
            id: "camp-1",
            code: "FESTIVE-EOSS-2026",
            name: "UrbanStyle End-of-Season Omnichannel Sale",
            description: "Seasonal markdowns",
            campaign_type: "end_of_season_sale",
            status: "active",
            allow_stacking: false,
            max_discount_pct: "35.00",
            min_margin_floor_pct: "18.00",
            rules: [],
          },
        ],
        "c4"
      );
    });

    renderCampaigns();

    await waitFor(() => {
      expect(screen.getByText("UrbanStyle")).toBeInTheDocument();
    });
    expect(screen.getByText("US-FASH-001")).toBeInTheDocument();
    expect(screen.getByText("85 shared")).toBeInTheDocument();
    expect(screen.getByText("UrbanStyle End-of-Season Omnichannel Sale")).toBeInTheDocument();
  });

  it("displays parsed campaign rules for review before saving", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/campaigns/understand")) {
        return jsonResponse(
          {
            status: "parsed",
            clarification_required: false,
            clarification_questions: [],
            ambiguous_fields: [],
            parsed_rules: {
              campaign_name: "Weekend Sale",
              discount_type: "percentage",
              discount_percentage: 30,
              discount_amount: null,
              eligible_products_categories: ["Jackets"],
              coupon_stacking_allowed: true,
              loyalty_eligible: true,
              purchase_conditions: ["Applicable to categories: Jackets"],
              refund_conditions: [],
              campaign_restrictions: ["Restricted to selected items in Jackets"],
              currency: "INR",
              minimum_margin_percent: null,
            },
            structured_config: {
              campaign_name: "Weekend Sale",
              discount_type: "percentage",
              discount_value: 30,
              eligible_categories: ["Jackets"],
              allow_loyalty_coupon: true,
              loyalty_points_enabled: true,
              currency: "INR",
              minimum_margin_percent: null,
              inventory_validation: true,
              price_validation: true,
              refund_points_reversal: true,
            },
            provider: "deterministic_fallback",
            model: "deterministic-fallback-v1",
          },
          "c5"
        );
      }
      if (url.endsWith("/retailer")) {
        return jsonResponse(SAMPLE_RETAILER, "c1");
      }
      return jsonResponse([], "c0");
    });

    renderCampaigns();
    fireEvent.click(screen.getByRole("button", { name: "Parse Rules for Review" }));

    await waitFor(() => {
      expect(screen.getByText("Reviewed Rules: Weekend Sale")).toBeInTheDocument();
    });
    expect(screen.getByText("30% off")).toBeInTheDocument();
    expect(screen.getByText("Jackets")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Confirm & Save Campaign" })).toBeInTheDocument();
  });
});
