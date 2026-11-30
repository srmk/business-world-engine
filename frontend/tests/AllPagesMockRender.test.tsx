import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { routeMockRequest } from "@/api/mockRouter";
import { AuthProvider } from "@/features/auth/AuthContext";
import { BusinessConfigurationPage } from "@/features/business-configuration/BusinessConfigurationPage";
import { BusinessProfilePage } from "@/features/business-profile/BusinessProfilePage";
import { CustomerStudioPage } from "@/features/customer-studio/CustomerStudioPage";
import { DigitalTwinPage } from "@/features/digital-twin/DigitalTwinPage";
import { FindingsReadinessPage } from "@/features/findings/FindingsReadinessPage";
import { IntegrationsPage } from "@/features/integrations/IntegrationsPage";
import { OnboardingPage } from "@/features/onboarding/OnboardingPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { ScenariosPage } from "@/features/scenarios/ScenariosPage";
import { SimulationsPage } from "@/features/simulations/SimulationsPage";
import { SystemStatusPage } from "@/features/system-status/SystemStatusPage";
import { TeamManagementPage } from "@/features/team/TeamManagementPage";

beforeEach(() => {
  window.sessionStorage.setItem("bwe.session.access_token", "mock-lenskart-access-token");
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const rawUrl = typeof input === "string" ? input : input.toString();
    const apiPath = rawUrl.replace(/^https?:\/\/[^/]+/, "").replace(/^\/api\/v1/, "");
    const payload = await routeMockRequest(apiPath, init);
    return new Response(payload === undefined ? null : JSON.stringify(payload), {
      status: payload === undefined ? 204 : 200,
      headers: { "Content-Type": "application/json" },
    });
  });
});

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

function renderPage(element: JSX.Element) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter>{element}</MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

describe("All Lenskart Pages Render Without Error", () => {
  it("renders TeamManagementPage (/team) with Lenskart members and roles", async () => {
    renderPage(<TeamManagementPage />);
    await waitFor(() => {
      expect(screen.getByText("Tenant Members (4)")).toBeInTheDocument();
    });
    expect(screen.getByText("Priya Sharma")).toBeInTheDocument();
  });

  it("renders IntegrationsPage (/integrations) with connectors, schemas, and snapshots", async () => {
    renderPage(<IntegrationsPage />);
    await waitFor(() => {
      expect(screen.getByText("Shopify Omnichannel Retail POS")).toBeInTheDocument();
    });
  });

  it("renders BusinessConfigurationPage (/configuration) with Lenskart policies and campaigns", async () => {
    renderPage(<BusinessConfigurationPage />);
    await waitFor(() => {
      expect(screen.getByText("Lenskart Omnichannel Business Policies v1.2")).toBeInTheDocument();
    });
  });

  it("renders SystemStatusPage (/)", async () => {
    renderPage(<SystemStatusPage />);
    await waitFor(() => {
      expect(screen.getByText("System Foundation Status")).toBeInTheDocument();
    });
  });

  it("renders BusinessProfilePage (/business-profile)", async () => {
    renderPage(<BusinessProfilePage />);
    await waitFor(() => {
      expect(screen.getByDisplayValue("Lenskart Solutions Private Limited")).toBeInTheDocument();
    });
  });

  it("renders OnboardingPage (/onboarding)", async () => {
    renderPage(<OnboardingPage />);
    await waitFor(() => {
      expect(screen.getByText(/Business Identity & Country Profile/i)).toBeInTheDocument();
    });
  });

  it("renders CustomerStudioPage (/customer-studio)", async () => {
    renderPage(<CustomerStudioPage />);
    await waitFor(() => {
      expect(screen.getByText("Priya (Lenskart Gold VIP Member)")).toBeInTheDocument();
    });
  });

  it("renders ScenariosPage (/scenarios)", async () => {
    renderPage(<ScenariosPage />);
    await waitFor(() => {
      expect(screen.getByText("Lenskart BOGO Gold Rush Flash Sale")).toBeInTheDocument();
    });
  });

  it("renders DigitalTwinPage", async () => {
    renderPage(<DigitalTwinPage />);
    await waitFor(() => {
      expect(screen.getAllByText(/Lenskart Omnichannel Digital Twin/i).length).toBeGreaterThan(0);
    });
  });

  it("renders SimulationsPage (/simulations)", async () => {
    renderPage(<SimulationsPage />);
    await waitFor(() => {
      expect(screen.getByText(/Lenskart Q4 Gold Rush/i)).toBeInTheDocument();
    });
  });

  it("renders FindingsReadinessPage (/findings)", async () => {
    renderPage(<FindingsReadinessPage />);
    await waitFor(() => {
      expect(screen.getByText(/BOPIS reservation hold latency/i)).toBeInTheDocument();
    });
  });

  it("renders ReportsPage (/reports)", async () => {
    renderPage(<ReportsPage />);
    await waitFor(() => {
      expect(screen.getByText("Lenskart Omnichannel Gold Rush Pre-Launch Verification Report")).toBeInTheDocument();
    });
  });
});
