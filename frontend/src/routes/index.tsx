import { createBrowserRouter } from "react-router-dom";

import { LoginPage } from "@/features/auth/LoginPage";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { BusinessConfigurationPage } from "@/features/business-configuration/BusinessConfigurationPage";
import { BusinessProfilePage } from "@/features/business-profile/BusinessProfilePage";
import { CustomerStudioPage } from "@/features/customer-studio/CustomerStudioPage";
import { FindingsReadinessPage } from "@/features/findings/FindingsReadinessPage";
import { IntegrationsPage } from "@/features/integrations/IntegrationsPage";
import { ReportsPage } from "@/features/reports/ReportsPage";
import { OnboardingPage } from "@/features/onboarding/OnboardingPage";
import { ScenariosPage } from "@/features/scenarios/ScenariosPage";
import { SimulationsPage } from "@/features/simulations/SimulationsPage";
import { NotFoundPage } from "@/features/system-status/NotFoundPage";
import { SystemStatusPage } from "@/features/system-status/SystemStatusPage";
import { TeamManagementPage } from "@/features/team/TeamManagementPage";
import { AppShell } from "@/layouts/AppShell";

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  { path: "/register", element: <RegisterPage /> },
  {
    path: "/",
    element: (
      <ProtectedRoute>
        <AppShell />
      </ProtectedRoute>
    ),
    children: [
      { index: true, element: <SystemStatusPage /> },
      { path: "onboarding", element: <OnboardingPage /> },
      { path: "business-profile", element: <BusinessProfilePage /> },
      { path: "team", element: <TeamManagementPage /> },
      { path: "integrations", element: <IntegrationsPage /> },
      { path: "configuration", element: <BusinessConfigurationPage /> },
      { path: "customer-studio", element: <CustomerStudioPage /> },
      { path: "scenarios", element: <ScenariosPage /> },
      { path: "simulations", element: <SimulationsPage /> },
      { path: "findings", element: <FindingsReadinessPage /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
