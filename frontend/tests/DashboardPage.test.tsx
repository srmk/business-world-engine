import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

import { DashboardPage } from "@/pages/DashboardPage";

afterEach(() => {
  vi.restoreAllMocks();
});

function renderDashboard() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>
  );
}

describe("DashboardPage", () => {
  it("renders real UrbanStyle metrics, integration states, and recent simulation findings", async () => {
    mockUseAuth.mockReturnValue({
      user: {
        company_name: "UrbanStyle",
        is_demo: true,
        onboarding_completed: true,
      },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      let data: unknown;
      if (url.endsWith("/onboarding")) {
        data = {
          status: "completed",
          configuration: {
            business_name: "UrbanStyle",
            industry: "Fashion Retail",
            country: "IN",
            currency: "INR",
            business_description: "Demo retailer",
            physical_store_count: 1,
            ecommerce_website_url: "https://urbanstyle.example",
            selected_channels: ["ecommerce", "physical_retail"],
            inventory_model: "shared",
          },
          integration_systems: [
            {
              key: "ecommerce_platform",
              label: "Ecommerce platform",
              state: "demo_connected",
              detail: "Simulated demo connection.",
            },
          ],
          retailer_id: "retailer-1",
          retailer_name: "UrbanStyle",
        };
      } else if (url.endsWith("/retailer")) {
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
          created_at: "2026-12-01T00:00:00Z",
          stores: [
            { id: "store-web", name: "UrbanStyle Online", channel_type: "ecommerce" },
            { id: "store-physical", name: "UrbanStyle Store", channel_type: "physical_retail" },
          ],
        };
      } else if (url.endsWith("/products")) {
        data = [{ id: "product-1", sku: "US-001", name: "Jacket" }];
      } else if (url.endsWith("/campaigns")) {
        data = [{ id: "campaign-1", name: "Winter Sale" }];
      } else if (url.endsWith("/simulations")) {
        data = [
          {
            id: "simulation-1",
            campaign_id: "campaign-1",
            name: "Winter Sale verification",
            status: "COMPLETED",
            simulation_mode: "FIXED",
            verdict: "BLOCKED",
            total_events: 8,
            created_at: "2026-12-07T10:00:00Z",
            completed_at: "2026-12-07T10:01:00Z",
            sessions: Array.from({ length: 20 }, (_, index) => ({
              id: `session-${index}`,
              status: "COMPLETED",
            })),
          },
        ];
      } else if (url.endsWith("/simulations/simulation-1/findings")) {
        data = [
          {
            id: "finding-1",
            simulation_id: "simulation-1",
            severity: "CRITICAL",
            status: "open",
            title: "Shared stock oversell",
          },
        ];
      } else {
        throw new Error(`Unexpected dashboard request: ${url}`);
      }

      return new Response(
        JSON.stringify({
          success: true,
          data,
          meta: { correlation_id: "c1", timestamp: "2026-12-08T00:00:00Z" },
        }),
        { status: 200 }
      );
    });

    renderDashboard();

    expect(await screen.findByText("Welcome to Business World Engine")).toBeInTheDocument();
    expect(screen.getByText("UrbanStyle — Demo Environment")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Run UrbanStyle Demo/ })).toHaveAttribute(
      "href",
      "/simulations/review"
    );
    await waitFor(() => {
      expect(screen.getByText("Total Products").parentElement).toHaveTextContent("1");
      expect(screen.getByText("Sales Channels").parentElement).toHaveTextContent("2");
      expect(screen.getByText("Physical Stores").parentElement).toHaveTextContent("1");
      expect(screen.getByText("Inventory Model").parentElement).toHaveTextContent("Shared");
      expect(screen.getByText("Previous Simulations").parentElement).toHaveTextContent("1");
      expect(screen.getByText("Open Critical Findings").parentElement).toHaveTextContent("1");
    });
    expect(await screen.findByText("Winter Sale verification")).toBeInTheDocument();
    expect(screen.getByText("20", { selector: "td" })).toBeInTheDocument();
    expect(screen.getAllByText("Demo connected").length).toBeGreaterThan(0);
    expect(fetchSpy).toHaveBeenCalled();
  });

  it("does not fetch or expose UrbanStyle catalog and simulation records to another retailer", async () => {
    mockUseAuth.mockReturnValue({
      user: {
        company_name: "Test Retail",
        is_demo: false,
        onboarding_completed: true,
      },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (!url.endsWith("/onboarding")) {
        throw new Error(`Unexpected unscoped request for a non-demo account: ${url}`);
      }
      return new Response(
        JSON.stringify({
          success: true,
          data: {
            status: "completed",
            configuration: {
              business_name: "Test Retail",
              industry: "Fashion",
              country: "IN",
              currency: "INR",
              business_description: "Configured business",
              physical_store_count: 1,
              ecommerce_website_url: "https://retailer.example",
              selected_channels: ["ecommerce", "physical_retail"],
              inventory_model: "shared",
            },
            integration_systems: [],
            retailer_id: "retailer-2",
            retailer_name: "Test Retail",
          },
          meta: { correlation_id: "c2", timestamp: "2026-12-08T00:00:00Z" },
        }),
        { status: 200 }
      );
    });

    renderDashboard();

    expect(await screen.findByText("Test Retail")).toBeInTheDocument();
    expect(screen.getByText("Retail data is not yet available for this retailer")).toBeInTheDocument();
    expect(screen.getByText(/Catalog, inventory, and simulation endpoints currently expose UrbanStyle demo data/)).toBeInTheDocument();
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledTimes(1);
    });
  });
});
