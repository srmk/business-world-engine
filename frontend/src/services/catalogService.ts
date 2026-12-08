import { apiRequest } from "@/services/apiClient";
import type {
  CampaignSummary,
  CampaignUnderstandingResponse,
  PersonaCohortGenerationResponse,
  PersonaSummary,
  ProductSummary,
  RetailerSummary,
  SharedInventoryItem,
  ShopperSummary,
  StructuredCampaignConfig,
} from "@/types/api";

export async function fetchActiveRetailer(): Promise<RetailerSummary> {
  return apiRequest<RetailerSummary>("/retailer");
}

export async function fetchProducts(): Promise<ProductSummary[]> {
  return apiRequest<ProductSummary[]>("/products");
}

export async function fetchSharedInventory(): Promise<SharedInventoryItem[]> {
  return apiRequest<SharedInventoryItem[]>("/inventory");
}

export async function fetchCampaigns(): Promise<CampaignSummary[]> {
  return apiRequest<CampaignSummary[]>("/campaigns");
}

export async function understandCampaignPrompt(payload: {
  prompt: string;
  campaign_name?: string;
  currency?: string;
}): Promise<CampaignUnderstandingResponse> {
  return apiRequest<CampaignUnderstandingResponse>("/campaigns/understand", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createReviewedCampaign(payload: {
  name: string;
  description: string;
  status?: "draft" | "active";
  structured_config?: StructuredCampaignConfig | null;
}): Promise<CampaignSummary> {
  return apiRequest<CampaignSummary>("/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchPersonas(): Promise<PersonaSummary[]> {
  return apiRequest<PersonaSummary[]>("/personas");
}

export async function fetchShoppers(): Promise<ShopperSummary[]> {
  return apiRequest<ShopperSummary[]>("/shoppers");
}

export async function generatePersonaCohort(payload?: {
  campaign_id?: string;
}): Promise<PersonaCohortGenerationResponse> {
  return apiRequest<PersonaCohortGenerationResponse>("/personas/generate", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
}
