import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ShoppersWorkspace } from "@/features/shoppers/ShoppersWorkspace";
import type {
  PersonaSummary,
  ShopperPopulationConfiguration,
  ShopperSummary,
} from "@/types/api";

const mocks = vi.hoisted(() => ({
  fetchActiveRetailer: vi.fn(),
  fetchCampaigns: vi.fn(),
  fetchPersonas: vi.fn(),
  fetchShopperPopulationConfiguration: vi.fn(),
  fetchShoppers: vi.fn(),
  generatePersonaCohort: vi.fn(),
  saveShopperPopulationConfiguration: vi.fn(),
}));

vi.mock("@/app/AuthProvider", () => ({
  useAuth: () => ({
    user: { retailer_id: "retailer-1", is_demo: true },
  }),
}));

vi.mock("@/services/catalogService", () => mocks);

const personaTypes = [
  "coupon_stacker",
  "cross_channel_returner",
  "flash_buyer",
  "normal_shopper",
] as const;

const configuration: ShopperPopulationConfiguration = {
  total_shoppers: 20,
  personas: personaTypes.map((persona_type) => ({
    persona_type,
    enabled: true,
    shopper_count: 5,
    behavior_intensity: "medium",
    preferred_channel: "omnichannel",
    shopping_objective: null,
  })),
  channel_distribution: { ecommerce: 10, physical_store: 10 },
  simulation_settings: {
    max_tool_calls_per_shopper: 8,
    concurrency_level: 5,
    seed: 42,
    reset_sandbox_state: false,
  },
};

const personas: PersonaSummary[] = personaTypes.map((persona_type, index) => ({
  id: `persona-${index}`,
  persona_id: `PERSONA_${persona_type.toUpperCase()}`,
  name: persona_type,
  persona_type,
  shopping_goal: `Goal for ${persona_type}`,
  behaviour_description: `Description for ${persona_type}`,
  shopping_preferences: {},
  preferred_channel: "omnichannel",
  decision_characteristics: {},
  potential_business_risks: [],
  adversarial: false,
  shopper_count: 5,
}));

const shoppers: ShopperSummary[] = Array.from({ length: 20 }, (_, index) => ({
  id: `shopper-${index}`,
  persona_id: `persona-${Math.floor(index / 5)}`,
  persona_code: `PERSONA_${personaTypes[Math.floor(index / 5)].toUpperCase()}`,
  persona_name: personaTypes[Math.floor(index / 5)],
  persona_type: personaTypes[Math.floor(index / 5)],
  customer_id: `CUST-${String(index + 1).padStart(3, "0")}`,
  handle: `shopper-${index}`,
  display_name: `Shopper ${index + 1}`,
  preferred_channel: index < 10 ? "ecommerce" : "physical_store",
  profile: {},
  shopping_objective: "Test shopper objective.",
  loyalty_points_balance: 100,
  status: "ready",
}));

function renderWorkspace() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={["/shoppers"]}>
        <ShoppersWorkspace />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

afterEach(() => {
  vi.clearAllMocks();
});

describe("ShoppersWorkspace", () => {
  it("saves persona counts and a reconciled channel split", async () => {
    mocks.fetchActiveRetailer.mockResolvedValue({ name: "UrbanStyle" });
    mocks.fetchCampaigns.mockResolvedValue([]);
    mocks.fetchPersonas.mockResolvedValue(personas);
    mocks.fetchShopperPopulationConfiguration.mockResolvedValue(configuration);
    mocks.fetchShoppers.mockResolvedValue(shoppers);
    mocks.saveShopperPopulationConfiguration.mockImplementation(async (saved) => {
      mocks.fetchShopperPopulationConfiguration.mockResolvedValue(saved);
      return saved;
    });

    renderWorkspace();

    const couponCount = await screen.findByRole("spinbutton", {
      name: "coupon_stacker shopper count",
    });
    fireEvent.change(couponCount, { target: { value: "4" } });
    expect(screen.getByRole("spinbutton", { name: "Total shoppers" })).toHaveValue(19);

    fireEvent.change(screen.getByRole("spinbutton", { name: "Ecommerce shopper count" }), {
      target: { value: "8" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save Configuration" }));

    await waitFor(() => {
      expect(mocks.saveShopperPopulationConfiguration).toHaveBeenCalledTimes(1);
    });
    const saved = mocks.saveShopperPopulationConfiguration.mock.calls[0][0] as
      ShopperPopulationConfiguration;
    expect(saved.total_shoppers).toBe(19);
    expect(saved.personas.find((persona) => persona.persona_type === "coupon_stacker")?.shopper_count)
      .toBe(4);
    expect(saved.channel_distribution).toEqual({ ecommerce: 8, physical_store: 11 });
    expect(await screen.findByText("Shopper configuration saved")).toBeInTheDocument();
  });
});
