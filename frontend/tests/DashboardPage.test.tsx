import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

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
  it("renders live backend health, SQLite readiness, and non-secret Gemini status", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/health")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              status: "ok",
              service: "Business World Engine",
              version: "0.2.0",
              environment: "local",
              timestamp: "2026-12-08T00:00:00Z",
            },
            meta: { correlation_id: "c1", timestamp: "2026-12-08T00:00:00Z" },
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/health/ready")) {
        return new Response(
          JSON.stringify({
            success: true,
            data: {
              status: "ready",
              service: "Business World Engine",
              version: "0.2.0",
              environment: "local",
              timestamp: "2026-12-08T00:00:00Z",
              checks: {
                database: { status: "ok", latency_ms: 1.1, detail: "sqlite_wal" },
                gemini: { status: "degraded", latency_ms: null, detail: "deterministic_fallback" },
              },
              gemini: {
                provider: "google_gemini",
                configured: false,
                active_mode: "deterministic_fallback",
                requested_mode: "auto",
                model: "gemini-2.5-flash",
                timeout_seconds: 30,
                max_output_tokens: 2048,
              },
            },
            meta: { correlation_id: "c2", timestamp: "2026-12-08T00:00:00Z" },
          }),
          { status: 200 }
        );
      }
      return new Response(
        JSON.stringify({
          success: true,
          data: {
            service: "Business World Engine",
            version: "0.2.0",
            environment: "local",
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
            domains: [
              {
                domain: "gemini_intelligence",
                layer: "intelligence",
                status: "active",
                description: "Secure Gemini module",
              },
            ],
          },
          meta: { correlation_id: "c3", timestamp: "2026-12-08T00:00:00Z" },
        }),
        { status: 200 }
      );
    });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("sqlite_wal")).toBeInTheDocument();
    });
    expect(screen.getByText("gemini-2.5-flash")).toBeInTheDocument();
    expect(screen.getByText("gemini_intelligence")).toBeInTheDocument();
  });

  it("displays an honest error state when the backend is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network offline"));

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Backend connection failed")).toBeInTheDocument();
    });
    expect(screen.getByText("Network offline")).toBeInTheDocument();
  });
});
