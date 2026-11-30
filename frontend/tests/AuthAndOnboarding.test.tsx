import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { LoginPage } from "@/features/auth/LoginPage";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { TeamManagementPage } from "@/features/team/TeamManagementPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

function renderWithAuth(initialEntries: string[]) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={initialEntries}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/team"
              element={
                <ProtectedRoute>
                  <TeamManagementPage />
                </ProtectedRoute>
              }
            />
            <Route
              path="/"
              element={
                <ProtectedRoute>
                  <div>Authenticated Workspace</div>
                </ProtectedRoute>
              }
            />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("Phase 2 Auth & RBAC UI", () => {
  it("redirects unauthenticated users from protected routes to /login", async () => {
    renderWithAuth(["/"]);

    await waitFor(() => {
      expect(screen.getByText("Sign in to Business World Engine")).toBeInTheDocument();
    });
  });

  it("logs in user and navigates to protected workspace", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/login")) {
        return new Response(
          JSON.stringify({
            access_token: "jwt-test-token",
            token_type: "bearer",
            expires_at: "2026-12-01T00:00:00Z",
            user: {
              id: "u-1",
              email: "admin@acme.example",
              full_name: "Acme Admin",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme Retail",
              slug: "acme-retail",
              status: "active",
              role_name: "tenant_admin",
            },
            permissions: ["team:read", "team:manage"],
          }),
          { status: 200 }
        );
      }
      return new Response(
        JSON.stringify({
          user: {
            id: "u-1",
            email: "admin@acme.example",
            full_name: "Acme Admin",
            is_active: true,
          },
          active_tenant: {
            id: "t-1",
            name: "Acme Retail",
            slug: "acme-retail",
            status: "active",
            role_name: "tenant_admin",
          },
          permissions: ["team:read", "team:manage"],
          tenants: [],
        }),
        { status: 200 }
      );
    });

    renderWithAuth(["/login"]);

    fireEvent.change(screen.getByLabelText("Work Email"), {
      target: { value: "admin@acme.example" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByText("Authenticated Workspace")).toBeInTheDocument();
    });
  });

  it("hides team management mutation controls when user lacks team:manage permission", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-2",
              email: "op@acme.example",
              full_name: "Retail Operator",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme Retail",
              slug: "acme-retail",
              status: "active",
              role_name: "retail_operator",
            },
            permissions: ["team:read"],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/team/members")) {
        return new Response(
          JSON.stringify([
            {
              membership_id: "m-1",
              user_id: "u-2",
              email: "op@acme.example",
              full_name: "Retail Operator",
              role_name: "retail_operator",
              status: "active",
              created_at: "2026-11-30T00:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/roles")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      return new Response("Not Found", { status: 404 });
    });

    renderWithAuth(["/team"]);

    await waitFor(() => {
      expect(screen.getByText("Tenant Members (1)")).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: "Add Team Member" })).not.toBeInTheDocument();
  });
});
