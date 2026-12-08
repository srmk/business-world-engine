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

export interface ManagedProduct {
  id: string;
  sku: string;
  name: string;
  category: string;
  description: string;
  cost_price: string;
  selling_price: string;
  minimum_margin_percent: string;
  normal_price_min: string;
  normal_price_max: string;
  available_stock: number;
  total_stock: number;
  reserved_quantity: number;
  allocated_quantity: number;
  safety_buffer: number;
  online_enabled: boolean;
  physical_store_enabled: boolean;
  online_available_quantity: number | null;
  physical_store_available_quantity: number | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProductManagementSummary {
  total_products: number;
  total_stock_units: number;
  low_stock_products: number;
  out_of_stock_products: number;
  inventory_value: string;
}

export interface ProductCatalogPage {
  items: ManagedProduct[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  categories: string[];
  retailer_name: string;
  currency: string;
  shared_inventory_enabled: boolean;
  summary: ProductManagementSummary;
}

export interface ProductActivity {
  movements: Array<{
    id: string;
    actor_user_id: string | null;
    movement_type: string;
    quantity_delta: number;
    quantity_before: number;
    quantity_after: number;
    source: string;
    reference: string | null;
    created_at: string;
  }>;
  recent_sales: Array<{
    order_id: string;
    order_number: string;
    channel_type: string;
    status: string;
    quantity: number;
    unit_paid_price: string;
    created_at: string;
  }>;
  current_reserved_quantity: number;
  reservation_history_available: boolean;
  recent_reservations: Array<{
    quantity: number;
    channel_type: string;
    status: string;
    created_at: string;
  }>;
}

export interface ProductUpsertPayload {
  sku: string;
  name: string;
  category: string;
  description: string;
  cost_price: string;
  selling_price: string;
  available_stock: number;
  safety_buffer: number;
  minimum_margin_percent: string;
  normal_price_min: string;
  normal_price_max: string;
  online_enabled: boolean;
  physical_store_enabled: boolean;
}

export interface ProductImportResult {
  created_count: number;
  updated_count: number;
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
  starts_at: string | null;
  ends_at: string | null;
  rules: CampaignRuleSummary[];
}

export type CampaignChannel =
  | "ecommerce"
  | "physical_store"
  | "pos"
  | "marketplace"
  | "mobile_app";

export interface StructuredCampaignConfig {
  campaign_name: string;
  discount_type: "percentage" | "fixed_amount";
  discount_value: number;
  eligible_categories: string[];
  eligible_product_skus: string[];
  applicable_channels: CampaignChannel[];
  minimum_cart_value: number | null;
  maximum_discount_amount: number | null;
  allow_loyalty_coupon: boolean;
  coupon_code: string | null;
  coupon_discount_type: "percentage" | "fixed_amount" | null;
  coupon_discount_value: number | null;
  coupon_eligibility: string | null;
  coupon_max_uses: number | null;
  coupon_per_customer_limit: number | null;
  loyalty_points_enabled: boolean;
  loyalty_points_earned: number;
  loyalty_redemption_conditions: string;
  currency: string;
  minimum_margin_percent: number | null;
  inventory_validation: boolean;
  price_validation: boolean;
  refund_points_reversal: boolean;
  channel_restrictions: CampaignChannel[];
  customer_eligibility: string;
  promotion_priority: number;
  rule_combinations: string[];
}

export interface CampaignUnderstandingRules {
  campaign_name: string;
  discount_type: "percentage" | "fixed_amount";
  discount_percentage: number | null;
  discount_amount: number | null;
  eligible_products_categories: string[];
  eligible_product_skus: string[];
  applicable_channels: CampaignChannel[];
  minimum_cart_value: number | null;
  maximum_discount_amount: number | null;
  coupon_stacking_allowed: boolean;
  coupon_code: string | null;
  coupon_discount_type: "percentage" | "fixed_amount" | null;
  coupon_discount_value: number | null;
  coupon_eligibility: string | null;
  coupon_max_uses: number | null;
  coupon_per_customer_limit: number | null;
  loyalty_eligible: boolean;
  loyalty_points_earned: number;
  loyalty_redemption_conditions: string;
  purchase_conditions: string[];
  refund_conditions: string[];
  campaign_restrictions: string[];
  channel_restrictions: CampaignChannel[];
  customer_eligibility: string;
  promotion_priority: number;
  rule_combinations: string[];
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

export interface CampaignValidationResponse {
  configuration_valid: boolean;
  checks: string[];
  risks: Array<{
    code: string;
    severity: "info" | "warning" | "critical";
    message: string;
    basis: string;
    preliminary: boolean;
  }>;
  evaluated_product_count: number;
  safety_verdict: "not_evaluated";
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

export interface SimulationSessionSummary {
  id: string;
  status: string;
}

export interface SimulationSummary {
  id: string;
  campaign_id: string;
  name: string;
  status: string;
  current_stage?: string;
  progress_pct?: number;
  simulation_mode: string;
  concurrency_level?: number;
  max_steps?: number;
  max_tool_calls_per_shopper?: number;
  shopper_timeout_seconds?: number;
  seed?: number;
  reset_sandbox_state?: boolean;
  inject_price_anomaly?: boolean;
  injected_anomaly_price?: string | number | null;
  gemini_mode?: string;
  verdict: string | null;
  total_events: number;
  error_message?: string | null;
  started_at?: string | null;
  analyzing_at?: string | null;
  created_at: string;
  completed_at: string | null;
  sessions: SimulationSessionSummary[];
}

export interface SimulationReviewValidation {
  retailer_name: string;
  campaign_id: string | null;
  campaign_name: string | null;
  configuration_valid: boolean;
  errors: string[];
  product_count: number;
  expected_shopper_count: number | null;
  active_shopper_count: number;
  persona_counts: Record<string, number>;
  channel_distribution: Record<string, number>;
  checked_at: string;
}

export interface SimulationStatusSummary {
  id: string;
  name: string;
  campaign_id: string;
  campaign_name: string | null;
  status: string;
  current_stage: string;
  progress_pct: number;
  simulation_mode: string;
  seed: number;
  verdict: string | null;
  total_events: number;
  error_message: string | null;
  shopper_status_counts: Record<string, number>;
  created_at: string;
  started_at: string | null;
  analyzing_at: string | null;
  completed_at: string | null;
}

export interface SimulationStreamEvent {
  topic: string;
  event_type: string;
  sequence_num: number | null;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface PublicSimulationEvent {
  id: string;
  simulation_id: string;
  shopper_id: string | null;
  store_id: string | null;
  sequence_num: number;
  event_type: string;
  channel_type: string;
  command_name: string;
  status: string;
  payload: Record<string, unknown>;
  state_before: Record<string, unknown>;
  state_after: Record<string, unknown>;
  correlation_id: string;
  created_at: string;
}

export interface SimulationShopperActivity {
  id: string;
  simulation_id: string;
  shopper_id: string;
  customer_id: string;
  persona_type: string;
  active_channel: string;
  status: string;
  tool_calls_count: number;
  goal_completed: boolean;
  completion_summary: string;
  error_count: number;
  last_error: string | null;
  session_state: Record<string, unknown>;
  started_at: string | null;
  completed_at: string | null;
  display_name: string;
  shopping_objective: string;
}

export interface SimulationFindingSummary {
  id: string;
  simulation_id: string;
  invariant_id: string;
  invariant_code: string;
  severity: string;
  status: string;
  title: string;
  description: string;
  expected_behavior: string;
  actual_behavior: string;
  affected_entities: Record<string, unknown>[];
  evidence_event_ids: string[];
  ai_explanation: Record<string, unknown> | null;
  created_at: string;
}

export interface SimulationCheckResult {
  id: string | null;
  simulation_id: string;
  invariant_id: string;
  check_code: string;
  invariant_code: string;
  name: string;
  status: string;
  severity: string;
  affected_transaction: Record<string, unknown> | null;
  evidence: Record<string, unknown>;
  expected_behavior: string;
  actual_behavior: string;
  evaluated_at: string;
}

export interface SimulationFixHistoryEntry {
  id: string;
  simulation_id: string;
  finding_id: string;
  finding_title: string;
  check_code: string;
  retest_simulation_id: string | null;
  fix_type: string;
  description: string;
  patch_payload: Record<string, unknown>;
  applied_by: string;
  verification_status: string;
  applied_at: string;
}

export interface SimulationResultsSummary {
  id: string;
  simulation_id: string;
  campaign_id: string;
  simulation_mode: string;
  seed: number;
  verdict: string;
  final_verdict: string;
  verdict_label: string;
  verdict_reasons: string[];
  policy_version: string;
  total_shoppers: number;
  completed_shoppers: number;
  total_events: number;
  total_orders: number;
  total_returns: number;
  total_refunds: number;
  channels_covered: string[];
  passed_checks: string[];
  failed_checks: string[];
  critical_findings_count: number;
  high_findings_count: number;
  findings_count: number;
  invariant_results: Record<string, unknown>[];
  total_estimated_exposure_inr: string;
  is_exposure_estimate: boolean;
  risk_assumptions: string[];
  calculation_breakdown: Record<string, unknown>[];
  executive_summary: Record<string, unknown>;
  report_payload: Record<string, unknown>;
  recommendations: Record<string, unknown>[];
  findings: SimulationFindingSummary[];
  generated_at: string;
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

export type ShopperPersonaType =
  | "coupon_stacker"
  | "cross_channel_returner"
  | "flash_buyer"
  | "normal_shopper";

export type ShopperPreferredChannel = "ecommerce" | "physical_store" | "omnichannel";

export interface ShopperPersonaSetting {
  persona_type: ShopperPersonaType;
  enabled: boolean;
  shopper_count: number;
  behavior_intensity: "low" | "medium" | "high";
  preferred_channel: ShopperPreferredChannel;
  shopping_objective: string | null;
}

export interface ShopperPopulationConfiguration {
  total_shoppers: number;
  personas: ShopperPersonaSetting[];
  channel_distribution: {
    ecommerce: number;
    physical_store: number;
  };
  simulation_settings: {
    max_tool_calls_per_shopper: number;
    concurrency_level: number;
    seed: number;
    reset_sandbox_state: boolean;
  };
}
