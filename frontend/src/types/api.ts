export interface ResponseMeta {
  correlation_id: string | null;
  timestamp: string;
}

export interface ApiResponse<T> {
  success: true;
  data: T;
  meta: ResponseMeta;
}

export interface ApiErrorDetail {
  loc?: string[];
  message?: string;
  type?: string;
  [key: string]: unknown;
}

export interface ApiErrorEnvelope {
  success: false;
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    correlation_id?: string | null;
  };
}

export interface LivenessData {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DependencyHealth {
  status: "ok" | "unavailable" | "degraded";
  latency_ms: number | null;
  detail: string | null;
}

export interface GeminiPublicStatus {
  provider: string;
  configured: boolean;
  active_mode: "live" | "deterministic_fallback";
  requested_mode: "auto" | "live" | "deterministic_fallback";
  model: string;
  timeout_seconds: number;
  max_output_tokens: number;
}

export interface ReadinessData {
  status: "ready" | "not_ready";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyHealth>;
  gemini: GeminiPublicStatus;
}

export interface DomainModuleStatus {
  domain: string;
  layer: "intelligence" | "runtime" | "retail_service" | "verification" | "foundation";
  status: "active" | "scaffolded";
  description: string;
}

export interface PlatformStatusData {
  service: string;
  version: string;
  environment: string;
  architecture_style: string;
  database_dialect: string;
  gemini: GeminiPublicStatus;
  domains: DomainModuleStatus[];
}

export interface StoreSummary {
  id: string;
  code: string;
  name: string;
  channel_type: string;
  city: string | null;
  state: string | null;
  country: string;
  timezone: string;
  is_active: boolean;
}

export interface RetailerSummary {
  id: string;
  code: string;
  name: string;
  industry: string;
  currency: string;
  shared_inventory_enabled: boolean;
  ecommerce_count: number;
  physical_store_count: number;
  status: string;
  created_at: string;
  stores: StoreSummary[];
}

export interface ProductSummary {
  id: string;
  sku: string;
  name: string;
  category: string;
  description: string;
  cost_price: string;
  normal_selling_price: string;
  minimum_permitted_price: string;
  maximum_permitted_price: string;
  current_selling_price: string;
  available_inventory: number;
  loyalty_eligible: boolean;
  is_active: boolean;
}

export interface SharedInventoryItem {
  id: string;
  product_id: string;
  sku: string;
  product_name: string;
  category: string;
  channel_scope: string;
  is_shared_pool: boolean;
  online_enabled: boolean;
  physical_store_enabled: boolean;
  total_quantity: number;
  reserved_quantity: number;
  allocated_quantity: number;
  safety_buffer: number;
  available_quantity: number;
  updated_at: string;
}

export interface CampaignRuleSummary {
  id: string;
  rule_code: string;
  rule_type: string;
  description: string;
  rule_config: Record<string, unknown>;
  priority: number;
  is_active: boolean;
}

export interface CampaignSummary {
  id: string;
  code: string;
  name: string;
  description: string;
  campaign_type: string;
  status: string;
  allow_stacking: boolean;
  max_discount_pct: string;
  min_margin_floor_pct: string;
  structured_config?: StructuredCampaignConfig | null;
  parser_provider?: string;
  rules: CampaignRuleSummary[];
}

export interface StructuredCampaignConfig {
  campaign_name: string;
  discount_type: "percentage" | "fixed_amount";
  discount_value: number;
  eligible_categories: string[];
  allow_loyalty_coupon: boolean;
  loyalty_points_enabled: boolean;
  currency: string;
  minimum_margin_percent: number | null;
  inventory_validation: boolean;
  price_validation: boolean;
  refund_points_reversal: boolean;
}

export interface CampaignUnderstandingRules {
  campaign_name: string;
  discount_type: "percentage" | "fixed_amount";
  discount_percentage: number | null;
  discount_amount: number | null;
  eligible_products_categories: string[];
  coupon_stacking_allowed: boolean;
  loyalty_eligible: boolean;
  purchase_conditions: string[];
  refund_conditions: string[];
  campaign_restrictions: string[];
  currency: string;
  minimum_margin_percent: number | null;
}

export interface CampaignUnderstandingResponse {
  status: "parsed" | "needs_clarification";
  clarification_required: boolean;
  clarification_questions: string[];
  ambiguous_fields: string[];
  parsed_rules: CampaignUnderstandingRules | null;
  structured_config: StructuredCampaignConfig | null;
  provider: string;
  model: string;
}

export interface PersonaSummary {
  id: string;
  persona_id: string;
  name: string;
  persona_type: string;
  shopping_goal: string;
  behaviour_description: string;
  shopping_preferences: Record<string, unknown>;
  preferred_channel: string;
  decision_characteristics: Record<string, unknown>;
  potential_business_risks: string[];
  adversarial: boolean;
  shopper_count: number;
}

export interface ShopperSummary {
  id: string;
  persona_id: string;
  persona_code: string;
  persona_name: string;
  persona_type: string;
  customer_id: string;
  handle: string;
  display_name: string;
  preferred_channel: string;
  profile: Record<string, unknown>;
  shopping_objective: string;
  loyalty_points_balance: number;
  status: string;
}

export interface PersonaCohortGenerationResponse {
  retailer_code: string;
  personas_count: number;
  shoppers_count: number;
  provider: string;
  model: string;
  personas: PersonaSummary[];
  shoppers: ShopperSummary[];
}
