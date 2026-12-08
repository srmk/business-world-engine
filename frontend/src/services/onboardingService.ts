import { apiRequest } from "@/services/apiClient";

export type SalesChannel =
  | "ecommerce"
  | "physical_retail"
  | "pos"
  | "mobile_app"
  | "marketplace";

export type InventoryModel = "shared" | "separate" | "warehouse" | "multiple_stores";
export type IntegrationState =
  | "connected"
  | "demo_connected"
  | "not_connected"
  | "requires_configuration";

export interface OnboardingConfiguration {
  business_name: string | null;
  industry: string | null;
  country: string | null;
  currency: string | null;
  business_description: string | null;
  physical_store_count: number | null;
  ecommerce_website_url: string | null;
  selected_channels: SalesChannel[];
  inventory_model: InventoryModel | null;
}

export interface IntegrationSetupStatus {
  key: string;
  label: string;
  state: IntegrationState;
  detail: string;
}

export interface OnboardingState {
  status: "not_started" | "draft" | "completed";
  configuration: OnboardingConfiguration;
  integration_systems: IntegrationSetupStatus[];
  retailer_id: string | null;
  retailer_name: string | null;
}

export function getOnboardingState(): Promise<OnboardingState> {
  return apiRequest<OnboardingState>("/onboarding");
}

export function saveOnboardingDraft(
  configuration: OnboardingConfiguration
): Promise<OnboardingState> {
  return apiRequest<OnboardingState>("/onboarding/draft", {
    method: "PUT",
    body: JSON.stringify({ configuration }),
  });
}

export function completeOnboarding(
  configuration: OnboardingConfiguration
): Promise<OnboardingState> {
  return apiRequest<OnboardingState>("/onboarding/complete", {
    method: "POST",
    body: JSON.stringify({ configuration }),
  });
}
