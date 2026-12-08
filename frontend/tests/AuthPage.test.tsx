import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/app/AuthProvider";
import { AuthPage } from "@/pages/AuthPage";
import { RequireAuth } from "@/routes/RequireAuth";
import { clearAccessToken, getAccessToken } from "@/services/authStorage";

const user = {
  id: "user-1",
  email: "operator@example.com",
  full_name: "Test Operator",
  company_name: "Test Retail",
  role: "owner",
  retailer_id: null,
  onboarding_completed: false,
  is_demo: false,
};

function renderAuth(path = "/login") {
  const router = createMemoryRouter(
    [
      { path: "/login", element: <AuthPage /> },
      { path: "/register", element: <AuthPage /> },
      { path: "/forgot-password", element: <AuthPage /> },
      {
        path: "/onboarding",
        element: (
          <RequireAuth>
            <h1>Onboarding destination</h1>
          </RequireAuth>
        ),
      },
      {
        path: "/",
        element: (
          <RequireAuth>
            <h1>Dashboard destination</h1>
          </RequireAuth>
        ),
      },
    ],
    { initialEntries: [path] }
  );
  return render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}

function jsonResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify({ success: true, data }), { status });
}

afterEach(() => {
  clearAccessToken();
  vi.restoreAllMocks();
});

describe("authentication experience", () => {
  it("logs in through the backend and redirects new users to onboarding", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        access_token: "new-session-token",
        token_type: "bearer",
        expires_at: "2026-12-08T12:00:00Z",
        redirect_to: "/onboarding",
        user,
      })
    );
    renderAuth();
    fireEvent.change(await screen.findByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "StrongPassword1!" } });
    fireEvent.click(screen.getByLabelText("Remember me"));
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Onboarding destination" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/login",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          email: "operator@example.com",
          password: "StrongPassword1!",
          remember_me: true,
        }),
      })
    );
    expect(getAccessToken()).toBe("new-session-token");
  });

  it("registers an account with accepted terms and sends the user to onboarding", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        access_token: "registered-token",
        token_type: "bearer",
        expires_at: "2026-12-08T12:00:00Z",
        redirect_to: "/onboarding",
        user,
      }, 201)
    );
    renderAuth("/register");
    fireEvent.change(await screen.findByLabelText("Full name"), { target: { value: "Test Operator" } });
    fireEvent.change(screen.getByLabelText("Company name"), { target: { value: "Test Retail" } });
    fireEvent.change(screen.getByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "StrongPassword1!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "StrongPassword1!" },
    });
    fireEvent.click(screen.getByLabelText("I agree to the Terms and Conditions."));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("heading", { name: "Onboarding destination" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/register",
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({
          full_name: "Test Operator",
          email: "operator@example.com",
          company_name: "Test Retail",
          password: "StrongPassword1!",
          accepted_terms: true,
        }),
      })
    );
  });

  it("loads the seeded demo session using the dedicated demo API", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        access_token: "demo-token",
        token_type: "bearer",
        expires_at: "2026-12-08T12:00:00Z",
        redirect_to: "/",
        user: { ...user, onboarding_completed: true, is_demo: true },
      })
    );
    renderAuth();
    fireEvent.click(await screen.findByRole("button", { name: "Explore UrbanStyle Demo" }));

    expect(await screen.findByRole("heading", { name: "Dashboard destination" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/auth/demo",
      expect.objectContaining({ method: "POST" })
    );
    expect(getAccessToken()).toBe("demo-token");
  });

  it("shows the backend reset confirmation without creating a local success fallback", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        submitted: true,
        email: "operator@example.com",
        message: "If an account exists, reset instructions have been generated.",
      })
    );
    renderAuth("/forgot-password");
    fireEvent.change(await screen.findByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(
      await screen.findByText("If an account exists, reset instructions have been generated.")
    ).toBeInTheDocument();
  });

  it("rejects mismatched registration passwords before making a request", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    renderAuth("/register");
    fireEvent.change(await screen.findByLabelText("Full name"), { target: { value: "Test Operator" } });
    fireEvent.change(screen.getByLabelText("Company name"), { target: { value: "Test Retail" } });
    fireEvent.change(screen.getByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "StrongPassword1!" } });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "DifferentPassword2!" },
    });
    fireEvent.click(screen.getByLabelText("I agree to the Terms and Conditions."));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Passwords do not match.");
    await waitFor(() => expect(fetchMock).not.toHaveBeenCalled());
  });

  it("rejects registration passwords that fail the backend policy before making a request", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    renderAuth("/register");
    fireEvent.change(await screen.findByLabelText("Full name"), {
      target: { value: "Test Operator" },
    });
    fireEvent.change(screen.getByLabelText("Company name"), {
      target: { value: "Test Retail" },
    });
    fireEvent.change(screen.getByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "password1234" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "password1234" },
    });
    fireEvent.click(screen.getByLabelText("I agree to the Terms and Conditions."));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Password must be at least 10 characters and include an uppercase letter, a lowercase letter, a number, and a symbol."
    );
    await waitFor(() => expect(fetchMock).not.toHaveBeenCalled());
  });

  it("shows field validation details returned by the registration API", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          success: false,
          error: {
            code: "VALIDATION_ERROR",
            message: "Request validation failed.",
            details: [
              {
                loc: ["body", "company_name"],
                message: "Value error, Company name is not allowed.",
                type: "value_error",
              },
            ],
          },
        }),
        { status: 422, headers: { "Content-Type": "application/json" } }
      )
    );
    renderAuth("/register");
    fireEvent.change(await screen.findByLabelText("Full name"), {
      target: { value: "Test Operator" },
    });
    fireEvent.change(screen.getByLabelText("Company name"), {
      target: { value: "Test Retail" },
    });
    fireEvent.change(screen.getByLabelText("Business email"), {
      target: { value: "operator@example.com" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "StrongPassword1!" },
    });
    fireEvent.change(screen.getByLabelText("Confirm password"), {
      target: { value: "StrongPassword1!" },
    });
    fireEvent.click(screen.getByLabelText("I agree to the Terms and Conditions."));
    fireEvent.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Company name is not allowed."
    );
  });
});
