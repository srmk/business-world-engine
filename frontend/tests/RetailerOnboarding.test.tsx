import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/app/AuthProvider";
import { RetailerOnboardingPage } from "@/pages/RetailerOnboardingPage";
import { RequireAuth } from "@/routes/RequireAuth";
import { clearAccessToken, storeAccessToken } from "@/services/authStorage";
import type { OnboardingConfiguration } from "@/services/onboardingService";

const initialConfiguration: OnboardingConfiguration = {
  business_name: "Acme Retail",
  industry: null,
  country: null,
  currency: null,
  business_description: null,
  physical_store_count: 0,
  ecommerce_website_url: null,
  selected_channels: [],
  inventory_model: null,
};

const integrationSystems = [
  {
    key: "ecommerce_platform",
    label: "Ecommerce platform",
    state: "requires_configuration",
    detail: "Configuration is required before connecting this system.",
  },
  {
    key: "pos_system",
    label: "POS system",
    state: "requires_configuration",
    detail: "Configuration is required before connecting this system.",
  },
];

const incompleteUser = {
  id: "user-1",
  email: "owner@example.com",
  full_name: "Retail Owner",
  company_name: "Acme Retail",
  role: "owner",
  retailer_id: null,
  onboarding_completed: false,
  is_demo: false,
};

function DashboardDestination() {
  const { state } = useLocation();
  const welcome =
    typeof state === "object" &&
    state !== null &&
    "welcomeMessage" in state &&
    typeof state.welcomeMessage === "string"
      ? state.welcomeMessage
      : "";
  return (
    <>
      <h1>Dashboard</h1>
      <p>{welcome}</p>
    </>
  );
}

function renderOnboarding() {
  const router = createMemoryRouter(
    [
      {
        path: "/onboarding",
        element: (
          <RequireAuth>
            <RetailerOnboardingPage />
          </RequireAuth>
        ),
      },
      { path: "/", element: <DashboardDestination /> },
    ],
    { initialEntries: ["/onboarding"] }
  );
  return render(
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}

function apiResponse(data: unknown, status = 200) {
  return new Response(JSON.stringify({ success: true, data }), { status });
}

afterEach(() => {
  clearAccessToken();
  vi.restoreAllMocks();
});

describe("retailer onboarding wizard", () => {
  it("persists draft progress, supports back navigation, and creates the retailer on completion", async () => {
    storeAccessToken("owner-session", false);
    let profileReadCount = 0;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (url.endsWith("/auth/me")) {
        profileReadCount += 1;
        const user =
          profileReadCount > 1
            ? {
                ...incompleteUser,
                retailer_id: "retailer-1",
                onboarding_completed: true,
              }
            : incompleteUser;
        return apiResponse(user);
      }
      if (url.endsWith("/onboarding") && method === "GET") {
        return apiResponse({
          status: "not_started",
          configuration: initialConfiguration,
          integration_systems: integrationSystems,
          retailer_id: null,
          retailer_name: null,
        });
      }
      if (url.endsWith("/onboarding/draft")) {
        return apiResponse({
          status: "draft",
          configuration: JSON.parse(String(init?.body)).configuration,
          integration_systems: integrationSystems,
          retailer_id: null,
          retailer_name: null,
        });
      }
      if (url.endsWith("/onboarding/complete")) {
        return apiResponse({
          status: "completed",
          configuration: JSON.parse(String(init?.body)).configuration,
          integration_systems: integrationSystems,
          retailer_id: "retailer-1",
          retailer_name: "Acme Retail",
        });
      }
      return apiResponse({});
    });

    renderOnboarding();
    expect(await screen.findByRole("heading", { name: "Business profile" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Industry / category"), {
      target: { value: "Fashion Retail" },
    });
    fireEvent.change(screen.getByLabelText("Country"), { target: { value: "IN" } });
    fireEvent.change(screen.getByLabelText("Currency"), { target: { value: "INR" } });
    fireEvent.change(screen.getByLabelText("Number of physical stores"), {
      target: { value: "1" },
    });
    fireEvent.change(screen.getByLabelText("Ecommerce website URL"), {
      target: { value: "https://shop.example.com" },
    });
    fireEvent.change(screen.getByLabelText("Business description"), {
      target: { value: "Fashion and accessories retailer" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("heading", { name: "Sales channels" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/onboarding/draft",
      expect.objectContaining({ method: "PUT" })
    );

    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(await screen.findByLabelText("Business name")).toHaveValue("Acme Retail");
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(await screen.findByRole("heading", { name: "Sales channels" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("checkbox", { name: /Ecommerce website/ }));
    fireEvent.click(screen.getByRole("checkbox", { name: /Physical retail stores/ }));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("heading", { name: "Inventory model" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: /Shared inventory across channels/ }));
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("heading", { name: "Business systems" })).toBeInTheDocument();
    expect(screen.getAllByText("Requires configuration")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Continue" }));

    expect(await screen.findByRole("heading", { name: "Review" })).toBeInTheDocument();
    expect(screen.getByText("Fashion Retail")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save and Continue" }));

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByText("Welcome to Acme Retail.")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        fetchMock.mock.calls.some(([url]) => String(url).endsWith("/onboarding/complete"))
      ).toBe(true);
    });
  });

  it("routes demo accounts away from onboarding", async () => {
    storeAccessToken("demo-session", true);
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      apiResponse({
        ...incompleteUser,
        company_name: "UrbanStyle",
        retailer_id: "urbanstyle-id",
        onboarding_completed: true,
        is_demo: true,
      })
    );
    renderOnboarding();

    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(String(fetchMock.mock.calls[0][0])).toContain("/auth/me");
  });
});
