import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/app/AuthProvider";
import { AppLayout } from "@/layouts/AppLayout";
import { CampaignsPage } from "@/pages/CampaignsPage";
import { BusinessEnvironmentPage } from "@/pages/BusinessEnvironmentPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { FindingsPage } from "@/pages/FindingsPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { ProductsInventoryPage } from "@/pages/ProductsInventoryPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { ShoppersPage } from "@/pages/ShoppersPage";
import { SimulationsPage } from "@/pages/SimulationsPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { RequireAuth } from "@/routes/RequireAuth";
import { clearAccessToken, storeAccessToken } from "@/services/authStorage";

afterEach(() => {
  clearAccessToken();
  vi.restoreAllMocks();
});

function renderRoute(path: string) {
  storeAccessToken("test-token", true);
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = String(input);
    if (url.includes("/auth/me")) {
      return new Response(
        JSON.stringify({
          success: true,
          data: {
            id: "user-1",
            email: "operator@example.com",
            full_name: "Test Operator",
            company_name: "Test Retail",
            role: "owner",
            retailer_id: null,
            onboarding_completed: true,
            is_demo: false,
          },
          meta: { correlation_id: "auth-c1", timestamp: "2026-12-08T00:00:00Z" },
        }),
        { status: 200 }
      );
    }
    if (url.endsWith("/onboarding")) {
      return new Response(
        JSON.stringify({
          success: true,
          data: {
            status: "completed",
            configuration: {
              business_name: "Test Retail",
              industry: "Fashion Retail",
              country: "IN",
              currency: "INR",
              business_description: "Test profile",
              physical_store_count: 1,
              ecommerce_website_url: "https://example.com",
              selected_channels: ["ecommerce", "physical_retail"],
              inventory_model: "shared",
            },
            integration_systems: [],
            retailer_id: "retailer-1",
            retailer_name: "Test Retail",
          },
        }),
        { status: 200 }
      );
    }
    return new Response(
      JSON.stringify({
        success: true,
        data: {
          status: "ok",
          service: "Business World Engine",
          version: "0.2.0",
          environment: "local",
          timestamp: "2026-12-08T00:00:00Z",
          architecture_style: "modular_monolith_asyncio_sqlite",
          database_dialect: "sqlite",
          gemini: {
            provider: "google_gemini",
            configured: false,
            active_mode: "deterministic_fallback",
            requested_mode: "auto",
            model: "gemini-2.5-flash",
            timeout_seconds: 30,
            max_output_tokens: 2048,
          },
          checks: {
            database: { status: "ok", latency_ms: 1.0, detail: "sqlite_wal" },
          },
          domains: [],
        },
        meta: { correlation_id: "c1", timestamp: "2026-12-08T00:00:00Z" },
      }),
      { status: 200 }
    );
  });

  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createMemoryRouter(
    [
      {
        path: "/",
        element: (
          <RequireAuth>
            <AppLayout />
          </RequireAuth>
        ),
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "environment", element: <BusinessEnvironmentPage /> },
          { path: "products", element: <ProductsInventoryPage /> },
          { path: "campaigns", element: <CampaignsPage /> },
          { path: "simulations", element: <SimulationsPage /> },
          { path: "shoppers", element: <ShoppersPage /> },
          { path: "findings", element: <FindingsPage /> },
          { path: "reports", element: <ReportsPage /> },
          { path: "settings", element: <SettingsPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
    { initialEntries: [path] }
  );

  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("AppLayout and modular workspace routes", () => {
  it("toggles mobile navigation drawer accessibly", async () => {
    renderRoute("/");
    const toggle = await screen.findByRole("button", { name: "Open navigation menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("navigation", { name: "Mobile Navigation" })).toBeInTheDocument();
  });

  it("explains manual business setup and links to manual inventory entry", async () => {
    renderRoute("/environment");
    expect(await screen.findByText("Saved manual setup")).toBeInTheDocument();
    expect(
      screen.getByText(/Channel selections are not live retailer-system connections/)
    ).toBeInTheDocument();
    expect(screen.getAllByText("Selected")).toHaveLength(2);
    expect(
      screen.getAllByRole("link", { name: "Products & Inventory" }).some(
        (link) => link.getAttribute("href") === "/products"
      )
    ).toBe(true);
    expect(
      await screen.findByTitle(
        "Business World Engine backend health; this is not a retailer-system connection."
      )
    ).toHaveTextContent("Backend connected");
  });

  it.each([
    ["/simulations", "Simulations"],
    ["/shoppers", "AI Shopper Configuration"],
    ["/findings", "Findings"],
    ["/reports", "Launch Verdict & Evidence Reports"],
    ["/environment", "Business Environment"],
    ["/products", "Products & Inventory"],
    ["/settings", "Settings"],
    ["/unknown", "Page Not Found"],
  ])("renders %s cleanly", async (path, heading) => {
    renderRoute(path);
    const headings = await screen.findAllByRole("heading", { name: heading });
    expect(headings.length).toBeGreaterThan(0);
  });
});
