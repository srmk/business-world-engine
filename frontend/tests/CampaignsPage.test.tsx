import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CampaignsPage } from "@/pages/CampaignsPage";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

afterEach(() => {
  vi.restoreAllMocks();
});

const CHANNELS = [
  {
    id: "store-web",
    code: "URBANSTYLE_WEB",
    name: "UrbanStyle ecommerce",
    channel_type: "ecommerce",
    city: "Bengaluru",
    state: "Karnataka",
    country: "IN",
    timezone: "Asia/Kolkata",
    is_active: true,
  },
  {
    id: "store-pos",
    code: "URBANSTYLE_POS",
    name: "UrbanStyle physical store",
    channel_type: "physical_store",
    city: "Bengaluru",
    state: "Karnataka",
    country: "IN",
    timezone: "Asia/Kolkata",
    is_active: true,
  },
];

const RETAILER = {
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
  stores: CHANNELS,
};

const PRODUCT = {
  id: "prod-4",
  sku: "US-FASH-004",
  name: "Limited Edition Biker Leather Jacket",
  category: "Outerwear",
  description: "Leather jacket",
  cost_price: "5200.00",
  normal_selling_price: "11999.00",
  minimum_permitted_price: "8499.00",
  maximum_permitted_price: "12999.00",
  current_selling_price: "9999.00",
  available_inventory: 1,
  loyalty_eligible: false,
  is_active: true,
};

const CONFIG = {
  campaign_name: "Weekend Sale",
  discount_type: "percentage" as const,
  discount_value: 30,
  eligible_categories: ["Outerwear"],
  eligible_product_skus: ["US-FASH-004"],
  applicable_channels: ["ecommerce", "physical_store"] as const,
  minimum_cart_value: null,
  maximum_discount_amount: null,
  allow_loyalty_coupon: true,
  coupon_code: "URBANLOYALTY30",
  coupon_discount_type: "percentage" as const,
  coupon_discount_value: 30,
  coupon_eligibility: "UrbanStyle loyalty members",
  coupon_max_uses: 500,
  coupon_per_customer_limit: 1,
  loyalty_points_enabled: true,
  loyalty_points_earned: 1,
  loyalty_redemption_conditions: "Eligible members",
  currency: "INR",
  minimum_margin_percent: null,
  inventory_validation: true,
  price_validation: true,
  refund_points_reversal: true,
  channel_restrictions: [],
  customer_eligibility: "",
  promotion_priority: 1,
  rule_combinations: [],
};

const CAMPAIGN = {
  id: "campaign-1",
  code: "WEEKEND-SALE",
  name: "Weekend Sale",
  description: "30% off selected products plus an additional loyalty coupon.",
  campaign_type: "weekend_flash_sale",
  status: "draft",
  allow_stacking: true,
  max_discount_pct: "30.00",
  min_margin_floor_pct: "0.00",
  structured_config: CONFIG,
  parser_provider: "seed",
  starts_at: null,
  ends_at: null,
  rules: [],
};

function jsonResponse(data: unknown, status = 200) {
  return new Response(
    JSON.stringify({
      success: true,
      data,
      meta: { correlation_id: "campaign-test", timestamp: "2026-12-08T00:00:00Z" },
    }),
    { status }
  );
}

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname + location.search}</div>;
}

function renderCampaigns({
  isDemo = true,
  companyName = "UrbanStyle",
}: {
  isDemo?: boolean;
  companyName?: string;
} = {}) {
  mockUseAuth.mockReturnValue({
    user: { company_name: companyName, is_demo: isDemo },
  });
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/campaigns"]}>
        <CampaignsPage />
        <LocationProbe />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("CampaignsPage", () => {
  it("loads the seeded vulnerable demo campaign and shows deterministic risk pre-checks", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/retailer")) return jsonResponse(RETAILER);
      if (url.endsWith("/products")) return jsonResponse([PRODUCT]);
      if (url.endsWith("/campaigns/validate")) {
        expect(init?.method).toBe("POST");
        return jsonResponse({
          configuration_valid: true,
          checks: ["Evaluated current product costs."],
          risks: [
            {
              code: "POTENTIAL_BELOW_COST_PRICE",
              severity: "critical",
              message: "The configured discounts may reduce the selling price below product cost.",
              basis: "US-FASH-004 current price and cost",
              preliminary: true,
            },
          ],
          evaluated_product_count: 1,
          safety_verdict: "not_evaluated",
        });
      }
      if (url.endsWith("/campaigns")) return jsonResponse([CAMPAIGN]);
      return jsonResponse([]);
    });

    renderCampaigns();

    expect(await screen.findByRole("heading", { name: "Campaign Builder" })).toBeInTheDocument();
    expect(screen.getByText("UrbanStyle")).toBeInTheDocument();
    expect(screen.getByLabelText("Campaign name")).toHaveValue("Weekend Sale");
    expect(screen.getByLabelText("Coupon code")).toHaveValue("URBANLOYALTY30");

    fireEvent.click(screen.getByRole("button", { name: "Validate Configuration" }));
    expect(
      await screen.findByText("The configured discounts may reduce the selling price below product cost.")
    ).toBeInTheDocument();
    expect(screen.getByText("Safety verdict: not evaluated")).toBeInTheDocument();
    expect(fetchSpy).toHaveBeenCalled();
  });

  it("uses the authenticated retailer API data for non-demo accounts", async () => {
    const otherRetailer = { ...RETAILER, id: "ret-other", code: "ACME", name: "Acme Retail" };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/retailer")) return jsonResponse(otherRetailer);
      if (url.endsWith("/products")) return jsonResponse([]);
      return jsonResponse([]);
    });

    renderCampaigns({ isDemo: false, companyName: "Acme Retail" });

    expect(await screen.findByText("Acme Retail")).toBeInTheDocument();
    expect(screen.queryByText("UrbanStyle — Demo Environment")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generate Campaign" })).toBeInTheDocument();
  });

  it("generates editable rules, saves the campaign, and carries its ID to AI Shoppers", async () => {
    const generatedConfig = {
      ...CONFIG,
      campaign_name: "Jacket Weekend",
      coupon_discount_value: null,
      coupon_discount_type: null,
      coupon_code: null,
    };
    const generatedResponse = {
      status: "parsed",
      clarification_required: false,
      clarification_questions: [],
      ambiguous_fields: [],
      parsed_rules: {
        campaign_name: "Jacket Weekend",
        discount_type: "percentage",
        discount_percentage: 30,
        discount_amount: null,
        eligible_products_categories: ["Outerwear"],
        eligible_product_skus: ["US-FASH-004"],
        applicable_channels: ["ecommerce", "physical_store"],
        minimum_cart_value: null,
        maximum_discount_amount: null,
        coupon_stacking_allowed: true,
        coupon_code: null,
        coupon_discount_type: null,
        coupon_discount_value: null,
        coupon_eligibility: null,
        coupon_max_uses: null,
        coupon_per_customer_limit: null,
        loyalty_eligible: true,
        loyalty_points_earned: 1,
        loyalty_redemption_conditions: "",
        purchase_conditions: [],
        refund_conditions: [],
        campaign_restrictions: [],
        channel_restrictions: [],
        customer_eligibility: "",
        promotion_priority: 1,
        rule_combinations: [],
        currency: "INR",
        minimum_margin_percent: null,
      },
      structured_config: generatedConfig,
      provider: "deterministic_fallback",
      model: "deterministic-fallback-v1",
    };
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/retailer")) return jsonResponse(RETAILER);
      if (url.endsWith("/products")) return jsonResponse([PRODUCT]);
      if (url.endsWith("/campaigns/understand")) {
        expect(init?.method).toBe("POST");
        return jsonResponse(generatedResponse);
      }
      if (url.endsWith("/campaigns")) {
        if (init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as { structured_config: typeof CONFIG };
          expect(body.structured_config.coupon_discount_value).toBe(35);
          return jsonResponse({ ...CAMPAIGN, id: "saved-1", name: "Jacket Weekend" }, 201);
        }
        return jsonResponse([CAMPAIGN]);
      }
      return jsonResponse([]);
    });

    renderCampaigns();
    fireEvent.click(await screen.findByRole("button", { name: "New" }));
    fireEvent.change(await screen.findByLabelText("Campaign description prompt"), {
      target: { value: "30% off selected Outerwear including US-FASH-004, with an additional loyalty coupon." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Generate Campaign" }));

    expect(await screen.findByText("Structured proposal generated")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Coupon discount type"), {
      target: { value: "percentage" },
    });
    fireEvent.change(screen.getByLabelText("Coupon discount (%)"), {
      target: { value: "35" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue to AI Shoppers" }));

    await waitFor(() => {
      expect(screen.getByTestId("location")).toHaveTextContent(
        "/shoppers?campaignId=saved-1"
      );
    });
    expect(fetchSpy).toHaveBeenCalled();
  });
});
