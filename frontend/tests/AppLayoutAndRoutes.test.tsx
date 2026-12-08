import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AppLayout } from "@/layouts/AppLayout";
import { CampaignsPage } from "@/pages/CampaignsPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { FindingsPage } from "@/pages/FindingsPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { ShoppersPage } from "@/pages/ShoppersPage";
import { SimulationsPage } from "@/pages/SimulationsPage";

afterEach(() => {
  vi.restoreAllMocks();
});

function renderRoute(path: string) {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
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
    )
  );

  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const router = createMemoryRouter(
    [
      {
        path: "/",
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> },
          { path: "campaigns", element: <CampaignsPage /> },
          { path: "simulations", element: <SimulationsPage /> },
          { path: "shoppers", element: <ShoppersPage /> },
          { path: "findings", element: <FindingsPage /> },
          { path: "reports", element: <ReportsPage /> },
          { path: "*", element: <NotFoundPage /> },
        ],
      },
    ],
    { initialEntries: [path] }
  );

  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}

describe("AppLayout and modular workspace routes", () => {
  it("toggles mobile navigation drawer accessibly", () => {
    renderRoute("/");
    const toggle = screen.getByRole("button", { name: "Open navigation menu" });
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("navigation", { name: "Mobile Navigation" })).toBeInTheDocument();
  });

  it.each([
    ["/simulations", "AsyncIO Simulation Console"],
    ["/shoppers", "Gemini Autonomous Shoppers"],
    ["/findings", "Deterministic Safety & Financial Risk"],
    ["/reports", "Launch Verdict & Evidence Reports"],
    ["/unknown", "Page Not Found"],
  ])("renders %s cleanly", (path, heading) => {
    renderRoute(path);
    expect(screen.getByText(heading)).toBeInTheDocument();
  });
});
