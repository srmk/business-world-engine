import { createBrowserRouter } from "react-router-dom";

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
import { AuthPage } from "@/pages/AuthPage";
import { RetailerOnboardingPage } from "@/pages/RetailerOnboardingPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { RequireAuth } from "@/routes/RequireAuth";
import { SimulationReviewPage } from "@/pages/SimulationReviewPage";
import { LiveSimulationPage } from "@/pages/LiveSimulationPage";

export const router = createBrowserRouter([
  { path: "/login", element: <AuthPage /> },
  { path: "/register", element: <AuthPage /> },
  { path: "/forgot-password", element: <AuthPage /> },
  {
    path: "/onboarding",
    element: (
      <RequireAuth>
        <RetailerOnboardingPage />
      </RequireAuth>
    ),
  },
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
      { path: "simulations/review", element: <SimulationReviewPage /> },
      { path: "simulations/:simulationId/live", element: <LiveSimulationPage /> },
      { path: "simulations", element: <SimulationsPage /> },
      { path: "shoppers", element: <ShoppersPage /> },
      { path: "findings", element: <FindingsPage /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);
