import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { NotFoundPage } from "@/features/system-status/NotFoundPage";
import { SystemStatusPage } from "@/features/system-status/SystemStatusPage";

function renderWithQuery(ui: React.ReactNode) {
  const client = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>{ui}</MemoryRouter>
    </QueryClientProvider>
  );
}

describe("SystemStatusPage", () => {
  it("renders loading state and then ready status when backend responds healthy", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/health/ready")) {
        return new Response(
          JSON.stringify({
            status: "ready",
            service: "Business World Engine",
            version: "0.1.0",
            environment: "local",
            timestamp: "2026-11-30T08:00:00Z",
            checks: {
              database: { status: "ok", latency_ms: 2.5, detail: null },
              redis: { status: "ok", latency_ms: 1.1, detail: null },
            },
          }),
          { status: 200, headers: { "X-Correlation-ID": "corr-ready-1" } }
        );
      }
      return new Response(
        JSON.stringify({
          status: "ok",
          service: "Business World Engine",
          version: "0.1.0",
          environment: "local",
          timestamp: "2026-11-30T08:00:00Z",
        }),
        { status: 200 }
      );
    });

    renderWithQuery(<SystemStatusPage />);
    expect(screen.getByLabelText("Checking backend health and readiness")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("READY")).toBeInTheDocument();
    });
    expect(screen.getByText("database")).toBeInTheDocument();
    expect(screen.getByText("redis")).toBeInTheDocument();
    expect(screen.getByText("corr-ready-1")).toBeInTheDocument();

    fetchMock.mockRestore();
  });

  it("renders degraded not_ready status when readiness returns 503", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/health/ready")) {
        return new Response(
          JSON.stringify({
            status: "not_ready",
            service: "Business World Engine",
            version: "0.1.0",
            environment: "local",
            timestamp: "2026-11-30T08:00:00Z",
            checks: {
              database: { status: "unavailable", latency_ms: null, detail: "Database connection failed" },
              redis: { status: "ok", latency_ms: 1.0, detail: null },
            },
          }),
          { status: 503 }
        );
      }
      return new Response(
        JSON.stringify({
          status: "ok",
          service: "Business World Engine",
          version: "0.1.0",
          environment: "local",
          timestamp: "2026-11-30T08:00:00Z",
        }),
        { status: 200 }
      );
    });

    renderWithQuery(<SystemStatusPage />);

    await waitFor(() => {
      expect(screen.getByText("NOT_READY")).toBeInTheDocument();
    });
    expect(screen.getByText("Database connection failed")).toBeInTheDocument();

    fetchMock.mockRestore();
  });

  it("renders error state when backend request fails", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("Network down"));

    renderWithQuery(<SystemStatusPage />);

    await waitFor(() => {
      expect(screen.getByText("Backend health check failed")).toBeInTheDocument();
    });
    expect(screen.getByText("Network down")).toBeInTheDocument();

    fetchMock.mockRestore();
  });

  it("renders 404 NotFoundPage for unknown routes", () => {
    render(
      <MemoryRouter initialEntries={["/nonexistent"]}>
        <Routes>
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText("404 — Page Not Found")).toBeInTheDocument();
  });
});
