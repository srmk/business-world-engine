import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

import { SimulationsWorkspace } from "@/features/simulations/SimulationsWorkspace";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("SimulationsWorkspace", () => {
  it("routes selected campaigns to the review step instead of launching directly", async () => {
    mockUseAuth.mockReturnValue({
      user: { company_name: "UrbanStyle", is_demo: true },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      const data = url.endsWith("/simulations")
        ? []
        : {
            total_shoppers: 20,
            personas: [],
            channel_distribution: { ecommerce: 10, physical_store: 10 },
            simulation_settings: {
              concurrency_level: 5,
              max_tool_calls_per_shopper: 8,
              seed: 42,
              reset_sandbox_state: false,
            },
          };
      return new Response(
        JSON.stringify({
          success: true,
          data,
          meta: { correlation_id: "sim-c1", timestamp: "2026-12-08T10:00:00Z" },
        }),
        { status: 200 }
      );
    });
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/simulations?campaignId=campaign-1"]}>
          <>
            <SimulationsWorkspace />
            <CurrentLocation />
          </>
        </MemoryRouter>
      </QueryClientProvider>
    );

    fireEvent.click(await screen.findByRole("button", { name: "Review Simulation" }));

    await waitFor(() => {
      expect(screen.getByTestId("current-location")).toHaveTextContent(
        "/simulations/review?campaignId=campaign-1"
      );
    });
    expect(
      fetchSpy.mock.calls.some(([input]) => String(input).endsWith("/simulations/start"))
    ).toBe(false);
  });
});

function CurrentLocation() {
  const location = useLocation();
  return (
    <output data-testid="current-location">
      {location.pathname}
      {location.search}
    </output>
  );
}
