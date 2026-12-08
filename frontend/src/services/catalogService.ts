import { apiRequest } from "@/services/apiClient";
import type {
  CampaignSummary,
  CampaignUnderstandingResponse,
  CampaignValidationResponse,
  PersonaCohortGenerationResponse,
  PersonaSummary,
  ProductSummary,
  ProductActivity,
  ProductCatalogPage,
  ProductImportResult,
  ProductUpsertPayload,
  RetailerSummary,
  SharedInventoryItem,
  ShopperSummary,
  ShopperPopulationConfiguration,
  StructuredCampaignConfig,
} from "@/types/api";
import { getApiBaseUrl, parseErrorResponse } from "@/services/apiClient";
import { getAccessToken } from "@/services/authStorage";

export async function fetchActiveRetailer(): Promise<RetailerSummary> {
  return apiRequest<RetailerSummary>("/retailer");
}

export async function fetchProducts(): Promise<ProductSummary[]> {
  return apiRequest<ProductSummary[]>("/products");
}

export async function fetchSharedInventory(): Promise<SharedInventoryItem[]> {
  return apiRequest<SharedInventoryItem[]>("/inventory");
}

export async function fetchManagedProducts(params: {
  search: string;
  category: string;
  stockStatus: string;
  productStatus: string;
  sortBy: string;
  sortOrder: string;
  page: number;
  pageSize: number;
}): Promise<ProductCatalogPage> {
  const query = new URLSearchParams({
    search: params.search,
    category: params.category,
    stock_status: params.stockStatus,
    product_status: params.productStatus,
    sort_by: params.sortBy,
    sort_order: params.sortOrder,
    page: String(params.page),
    page_size: String(params.pageSize),
  });
  if (!params.search) query.delete("search");
  if (!params.category) query.delete("category");
  return apiRequest<ProductCatalogPage>(`/catalog/products?${query.toString()}`);
}

export async function createManagedProduct(
  payload: ProductUpsertPayload
): Promise<ProductCatalogPage["items"][number]> {
  return apiRequest<ProductCatalogPage["items"][number]>("/catalog/products", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateManagedProduct(
  productId: string,
  payload: ProductUpsertPayload
): Promise<ProductCatalogPage["items"][number]> {
  return apiRequest<ProductCatalogPage["items"][number]>(`/catalog/products/${productId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function archiveManagedProduct(productId: string): Promise<void> {
  await apiRequest<void>(`/catalog/products/${productId}`, { method: "DELETE" });
}

export async function restoreManagedProduct(productId: string): Promise<void> {
  await apiRequest<void>(`/catalog/products/${productId}/restore`, { method: "POST" });
}

export async function fetchProductActivity(productId: string): Promise<ProductActivity> {
  return apiRequest<ProductActivity>(`/catalog/products/${productId}/activity`);
}

export async function importManagedProducts(csvText: string): Promise<ProductImportResult> {
  return apiRequest<ProductImportResult>("/catalog/products/import", {
    method: "POST",
    headers: { "Content-Type": "text/csv; charset=utf-8" },
    body: csvText,
  });
}

export async function downloadManagedProductsCsv(): Promise<Blob> {
  const headers = new Headers({ Accept: "text/csv" });
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(`${getApiBaseUrl()}/catalog/products/export`, { headers });
  if (!response.ok) throw await parseErrorResponse(response);
  return response.blob();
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
  status?: "draft" | "active" | "paused" | "archived";
  starts_at?: string | null;
  ends_at?: string | null;
  structured_config?: StructuredCampaignConfig | null;
}): Promise<CampaignSummary> {
  return apiRequest<CampaignSummary>("/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateReviewedCampaign(
  campaignId: string,
  payload: {
    name: string;
    description: string;
    status: "draft";
    starts_at: string | null;
    ends_at: string | null;
    structured_config: StructuredCampaignConfig;
  }
): Promise<CampaignSummary> {
  return apiRequest<CampaignSummary>(`/campaigns/${campaignId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function validateCampaignConfiguration(
  structured_config: StructuredCampaignConfig
): Promise<CampaignValidationResponse> {
  return apiRequest<CampaignValidationResponse>("/campaigns/validate", {
    method: "POST",
    body: JSON.stringify({ structured_config }),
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

export async function fetchShopperPopulationConfiguration(): Promise<ShopperPopulationConfiguration> {
  return apiRequest<ShopperPopulationConfiguration>("/population-configuration");
}

export async function saveShopperPopulationConfiguration(
  configuration: ShopperPopulationConfiguration
): Promise<ShopperPopulationConfiguration> {
  return apiRequest<ShopperPopulationConfiguration>("/population-configuration", {
    method: "PUT",
    body: JSON.stringify(configuration),
  });
}
