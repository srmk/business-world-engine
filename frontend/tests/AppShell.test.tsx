import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { AppShell } from "@/layouts/AppShell";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("AppShell responsive navigation & accessibility", () => {
  it("toggles accessible mobile navigation drawer with aria-expanded and aria-controls", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: { id: "u-1", email: "op@acme.example", full_name: "Op", is_active: true },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "retail_operator",
            },
            permissions: ["onboarding:read"],
            tenants: [],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/onboarding/status")) {
        return new Response(
          JSON.stringify({ is_complete: true, completed_steps: 4, total_steps: 4 }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({}), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter initialEntries={["/"]}>
            <Routes>
              <Route path="/" element={<AppShell />}>
                <Route index element={<div>Home View</div>} />
              </Route>
            </Routes>
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>,
    );

    const toggleBtn = await screen.findByRole("button", { name: "Open navigation menu" });
    expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
    expect(toggleBtn).toHaveAttribute("aria-controls", "mobile-primary-nav");

    fireEvent.click(toggleBtn);

    await waitFor(() => {
      expect(screen.getByRole("navigation", { name: "Mobile Navigation" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Close navigation menu" })).toHaveAttribute(
        "aria-expanded",
        "true",
      );
    });
  });
});
