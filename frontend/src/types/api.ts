export interface ApiErrorDetail {
  loc?: string[];
  message: string;
  type?: string;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: ApiErrorDetail[];
  correlation_id: string | null;
}

export interface ApiErrorEnvelope {
  error: ApiErrorBody;
}

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface DependencyHealth {
  status: string;
  latency_ms: number | null;
  detail: string | null;
}

export interface ReadinessResponse {
  status: "ready" | "not_ready";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  checks: Record<string, DependencyHealth>;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface TenantSummary {
  id: string;
  name: string;
  slug: string;
  status: string;
  role_name: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_at: string;
  user: User;
  active_tenant: TenantSummary;
  permissions: string[];
}

export interface MeResponse {
  user: User;
  active_tenant: TenantSummary;
  permissions: string[];
  tenants: TenantSummary[];
}

export interface BusinessProfile {
  id: string;
  tenant_id: string;
  business_name: string;
  industry: string;
  country: string;
  default_currency: string;
  timezone: string;
  website: string | null;
  administrator_user_id: string | null;
  administrator_name: string | null;
  administrator_email: string | null;
  onboarding_status: "in_progress" | "completed";
  onboarding_completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface BusinessProfileUpsertRequest {
  business_name: string;
  industry: string;
  country: string;
  default_currency: string;
  timezone: string;
  website: string | null;
  administrator_user_id?: string | null;
  administrator_name?: string | null;
  administrator_email?: string | null;
}

export interface BusinessLocation {
  id: string;
  tenant_id: string;
  code: string;
  name: string;
  location_type: "store" | "warehouse" | "fulfillment_center";
  country: string;
  timezone: string;
  address_line1: string | null;
  city: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface LocationCreateRequest {
  code: string;
  name: string;
  location_type: "store" | "warehouse" | "fulfillment_center";
  country: string;
  timezone: string;
  address_line1?: string | null;
  city?: string | null;
}

export interface SalesChannel {
  id: string;
  tenant_id: string;
  code: string;
  name: string;
  channel_type: "online" | "pos" | "marketplace";
  currency: string;
  is_active: boolean;
  linked_location_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface ChannelCreateRequest {
  code: string;
  name: string;
  channel_type: "online" | "pos" | "marketplace";
  currency: string;
}

export interface OnboardingStepStatus {
  key: string;
  title: string;
  completed: boolean;
  detail: string;
}

export interface OnboardingStatus {
  tenant_id: string;
  onboarding_status: string;
  is_complete: boolean;
  dashboard_accessible: boolean;
  completed_steps: number;
  total_steps: number;
  steps: OnboardingStepStatus[];
}

export type RoleName = "tenant_admin" | "retail_operator" | "qa_analyst" | "viewer";

export interface RoleDefinition {
  id: string;
  name: RoleName;
  description: string;
  permissions: string[];
}

export interface TeamMember {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role_name: RoleName;
  status: "active" | "disabled" | "invited";
  created_at: string;
}

export interface TeamMemberCreateRequest {
  email: string;
  full_name: string;
  role_name: RoleName;
  temporary_password?: string | null;
}

export interface TeamMemberUpdateRequest {
  role_name?: RoleName;
  status?: "active" | "disabled";
}

export type SourceType =
  | "csv_file"
  | "excel_file"
  | "json_file"
  | "rest_api"
  | "webhook"
  | "ecommerce"
  | "pos"
  | "erp"
  | "readonly_db";

export type CanonicalDomain =
  | "products"
  | "product_variants"
  | "inventory"
  | "prices"
  | "promotions"
  | "coupons"
  | "orders"
  | "returns"
  | "refunds"
  | "loyalty_accounts"
  | "loyalty_entries";

export interface IntegrationConnection {
  id: string;
  tenant_id: string;
  name: string;
  source_type: SourceType;
  canonical_domain: CanonicalDomain;
  status: string;
  connection_health: string;
  last_tested_at: string | null;
  last_successful_sync_at: string | null;
  config_metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface ConnectionTestResult {
  connection_id: string;
  ok: boolean;
  connection_health: string;
  message: string;
  checked_at: string;
}

export interface CanonicalFieldSpec {
  name: string;
  field_type: string;
  required: boolean;
  description: string;
}

export interface CanonicalDomainSchema {
  domain: CanonicalDomain;
  schema_version: string;
  fields: CanonicalFieldSpec[];
}

export interface FieldMapping {
  id: string;
  connection_id: string;
  canonical_domain: string;
  version: number;
  schema_version: string;
  mapping_rules: Record<string, string>;
  is_active: boolean;
  created_at: string;
}

export interface UploadPreview {
  sync_run_id: string;
  connection_id: string;
  source_filename: string;
  file_sha256: string;
  total_rows: number;
  detected_fields: Array<{ name: string; inferred_type: string; sample_values: string[] }>;
  preview_rows: Array<Record<string, string | null>>;
  suggested_mapping: Record<string, string>;
}

export interface SyncErrorItem {
  id: string;
  row_number: number;
  field_name: string | null;
  error_code: string;
  message: string;
  raw_excerpt: Record<string, unknown>;
  created_at: string;
}

export interface SyncRun {
  id: string;
  connection_id: string;
  mapping_version: number | null;
  schema_version: string;
  status: string;
  source_filename: string | null;
  file_sha256: string | null;
  total_rows: number;
  processed_rows: number;
  accepted_rows: number;
  rejected_rows: number;
  progress_percent: number;
  source_cutoff_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface SyncRunDetail extends SyncRun {
  detected_fields: Array<Record<string, unknown>>;
  preview_rows: Array<Record<string, unknown>>;
  errors: SyncErrorItem[];
}

export interface DataQualityReport {
  tenant_id: string;
  connection_health_summary: Record<string, number>;
  last_successful_sync_at: string | null;
  data_freshness_hours: number | null;
  required_field_completeness_pct: number;
  record_rejection_rate_pct: number;
  domain_coverage: Record<string, number>;
  referential_integrity_issues: Array<{
    code: string;
    domain: string;
    count: number;
    message: string;
  }>;
  temporal_warnings: Array<{
    code: string;
    severity: string;
    message: string;
    inventory_cutoff_at: string | null;
    comparison_cutoff_at: string | null;
  }>;
}

export interface DigitalTwinSnapshot {
  id: string;
  tenant_id: string;
  name: string;
  status: string;
  canonical_schema_version: string;
  content_hash: string;
  included_sync_run_ids: string[];
  source_cutoff_at: string | null;
  temporal_warnings: Array<{ code?: string; message?: string }>;
  data_quality_summary: Record<string, unknown>;
  domain_counts: Record<string, number>;
  currency_assumptions: string;
  timezone_assumptions: string;
  created_at: string;
}

export interface ChannelPolicyOverride {
  channel_code: string;
  minimum_selling_price: string | null;
  minimum_net_margin_pct: string | null;
  max_order_discount_pct: string | null;
  allow_promotion_stacking: boolean | null;
  max_coupons_per_order: number | null;
  safety_stock_buffer: number | null;
}

export interface LocationPolicyOverride {
  location_code: string;
  safety_stock_buffer: number | null;
  reservation_ttl_seconds: number | null;
  allow_negative_available_to_sell: boolean | null;
}

export interface BusinessPolicyPayload {
  pricing_cost: {
    minimum_selling_price: string | null;
    require_cost_basis_for_margin: boolean;
    allow_sale_below_cost: boolean;
    max_price_change_pct: string | null;
  };
  margin_thresholds: {
    minimum_net_margin_pct: string;
    warning_margin_pct: string | null;
  };
  discount_limits: {
    max_item_discount_pct: string;
    max_order_discount_pct: string;
    max_order_discount_amount: string | null;
  };
  promotion_compatibility: {
    allow_promotion_stacking: boolean;
    incompatible_promotion_pairs: Array<[string, string]>;
    stacking_priority_mode: "highest_priority_first" | "best_for_customer" | "sequential";
  };
  coupon_rules: {
    max_coupons_per_order: number;
    allow_coupon_with_promotion: boolean;
    enforce_single_use_atomicity: boolean;
    enforce_validity_window: boolean;
  };
  inventory_policy: {
    availability_formula:
      | "on_hand_minus_reserved_allocated_safety"
      | "on_hand_minus_reserved"
      | "on_hand_only";
    allow_negative_available_to_sell: boolean;
    reservation_ttl_seconds: number;
    concurrency_control_mode:
      | "atomic_row_lock"
      | "optimistic_version_check"
      | "unprotected_demo";
    default_safety_stock: number;
  };
  order_checkout: {
    max_quantity_per_sku: number | null;
    max_order_total: string | null;
    require_reservation_before_commit: boolean;
    allow_partial_fulfillment: boolean;
  };
  return_refund: {
    return_window_days: number;
    allow_partial_returns: boolean;
    max_refund_exceeds_paid_amount: boolean;
    idempotent_refund_enforcement: boolean;
    restock_on_return: boolean;
  };
  loyalty_rules: {
    loyalty_enabled: boolean;
    earn_points_per_currency_unit: string | null;
    point_redemption_value: string | null;
    allow_loyalty_with_coupons: boolean;
    reverse_points_on_return: "proportional" | "full_on_any_return" | "none";
  };
  overrides: {
    channel_overrides: ChannelPolicyOverride[];
    location_overrides: LocationPolicyOverride[];
  };
}

export interface BusinessConfigurationVersion {
  id: string;
  tenant_id: string;
  configuration_id: string;
  version_number: number;
  status: "draft" | "published" | "superseded";
  policy_payload: BusinessPolicyPayload;
  change_reason: string;
  content_hash: string;
  created_by_user_id: string | null;
  updated_by_user_id: string | null;
  published_by_user_id: string | null;
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface BusinessConfigurationSummary {
  id: string;
  tenant_id: string;
  name: string;
  description: string;
  active_published_version_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface BusinessConfigurationDetail extends BusinessConfigurationSummary {
  versions: BusinessConfigurationVersion[];
}

export interface PolicyDiffEntry {
  path: string;
  change_type: "added" | "removed" | "modified";
  old_value: unknown;
  new_value: unknown;
}

export interface ConfigurationCompareResult {
  configuration_id: string;
  from_version: number;
  to_version: number;
  from_content_hash: string;
  to_content_hash: string;
  difference_count: number;
  differences: PolicyDiffEntry[];
}

export interface CampaignVersion {
  id: string;
  campaign_id: string;
  version_number: number;
  status: "draft" | "published" | "superseded";
  business_configuration_version_id: string;
  target_channel_codes: string[];
  target_location_codes: string[];
  promotion_codes: string[];
  coupon_codes: string[];
  starts_at: string | null;
  ends_at: string | null;
  change_reason: string;
  content_hash: string;
  published_at: string | null;
  created_at: string;
}

export interface CampaignSummary {
  id: string;
  name: string;
  description: string;
  active_published_version_id: string | null;
  created_at: string;
}

export interface CampaignDetail extends CampaignSummary {
  versions: CampaignVersion[];
}

export type PersonaCategory =
  | "promotion_sensitive"
  | "coupon_stacking"
  | "repeated_coupon_redemption"
  | "high_frequency_checkout"
  | "cross_channel_shopper"
  | "last_item_competitor"
  | "return_refund_abuse"
  | "loyalty_exploitation"
  | "baseline_normal";

export interface BehavioralTraits {
  purchase_frequency: "low" | "medium" | "high" | "burst";
  price_sensitivity: string;
  coupon_usage: "none" | "occasional" | "aggressive" | "adversarial";
  impulse_buying: string;
  loyalty_usage: "none" | "normal" | "maximizer" | "exploitative";
  return_tendency: string;
  channel_preference: "online_only" | "pos_only" | "omnichannel" | "channel_arbitrage";
  shopping_time_preference:
    | "off_peak"
    | "business_hours"
    | "peak_flash_sale"
    | "concurrent_burst";
  concurrency_aggression: number;
}

export interface PersonaPayload {
  name: string;
  category: PersonaCategory;
  summary: string;
  behavioral_traits: BehavioralTraits;
  intended_behaviors: string[];
  allowed_action_hints: string[];
  demographics?: {
    region_label?: string | null;
    segment_label?: string | null;
  } | null;
}

export interface PersonaVersion {
  id: string;
  persona_id: string;
  version_number: number;
  status: string;
  persona_payload: PersonaPayload;
  provider: string;
  model_name: string | null;
  prompt_version: string | null;
  generation_seed: number | null;
  content_hash: string;
  created_at: string;
}

export interface PersonaRecord {
  id: string;
  tenant_id: string;
  name: string;
  category: PersonaCategory;
  source_type: string;
  is_selected: boolean;
  active_version_id: string | null;
  active_version: PersonaVersion | null;
  created_at: string;
  updated_at: string;
}

export interface PersonaCategoryInfo {
  category: PersonaCategory;
  description: string;
}

export interface PersonaGenerateResponse {
  provider: string;
  model_name: string;
  prompt_version: string;
  generation_seed: number | null;
  saved_to_library: boolean;
  generated_personas: PersonaPayload[];
  saved_records: PersonaRecord[];
}

export type ScenarioCategory =
  | "promotion_discount_stacking"
  | "pricing_margin_violation"
  | "concurrent_inventory_race"
  | "cross_channel_return_loyalty"
  | "coupon_reuse_limit"
  | "duplicate_refund"
  | "loyalty_inconsistency";

export interface ScenarioStep {
  step_order: number;
  command: string;
  channel_type: "online" | "pos" | "marketplace";
  location_code?: string | null;
  parameters: Record<string, string | number | boolean>;
  idempotency_key?: string | null;
  preconditions?: string[];
}

export interface ActorJourneyPlan {
  actor_key: string;
  persona_category: PersonaCategory;
  persona_id?: string | null;
  channel_type: "online" | "pos" | "marketplace";
  concurrency_group?: string | null;
  steps: ScenarioStep[];
}

export interface ScenarioLimits {
  max_actors: number;
  max_total_steps: number;
  max_duration_seconds: number;
  concurrent_execution: boolean;
}

export interface ScenarioPayload {
  name: string;
  category: ScenarioCategory;
  description: string;
  required_data_domains: string[];
  target_invariants: string[];
  actor_journeys: ActorJourneyPlan[];
  limits: ScenarioLimits;
  expected_outcome: string;
}

export interface ValidationGateResult {
  gate: string;
  passed: boolean;
  messages: string[];
}

export interface ScenarioValidationReport {
  passed: boolean;
  gates: ValidationGateResult[];
  checked_config_version_id: string | null;
  checked_snapshot_id: string | null;
}

export interface ScenarioVersion {
  id: string;
  scenario_id: string;
  version_number: number;
  status: string;
  scenario_payload: ScenarioPayload;
  validation_report: ScenarioValidationReport;
  business_configuration_version_id: string | null;
  snapshot_id: string | null;
  provider: string;
  model_name: string | null;
  prompt_version: string | null;
  generation_seed: number | null;
  content_hash: string;
  created_at: string;
}

export interface ScenarioRecord {
  id: string;
  tenant_id: string;
  name: string;
  category: ScenarioCategory;
  source_type: string;
  is_enabled: boolean;
  active_version_id: string | null;
  active_version: ScenarioVersion | null;
  created_at: string;
  updated_at: string;
}

export interface ScenarioTemplate {
  category: ScenarioCategory;
  description: string;
  template: ScenarioPayload;
}

export interface ScenarioGenerateResponse {
  provider: string;
  model_name: string;
  prompt_version: string;
  generation_seed: number | null;
  saved_to_library: boolean;
  generated_scenarios: ScenarioPayload[];
  validation_reports: ScenarioValidationReport[];
  saved_records: ScenarioRecord[];
}

export interface DigitalTwinWorkspace {
  id: string;
  tenant_id: string;
  name: string;
  status: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  campaign_version_id: string | null;
  currency: string;
  seed: number;
  baseline_hash: string;
  current_state_hash: string | null;
  created_at: string;
  updated_at: string;
}

export interface TwinInventoryPosition {
  id: string;
  sku: string;
  location_code: string;
  on_hand: number;
  reserved: number;
  allocated: number;
  safety_stock: number;
  version: number;
}

export interface TwinOrder {
  id: string;
  actor_key: string;
  channel_code: string;
  location_code: string;
  currency: string;
  subtotal: string;
  discount_total: string;
  loyalty_discount_total: string;
  total: string;
  refunded_total: string;
  points_earned: number;
  points_redeemed: number;
  applied_promotions: string[];
  applied_coupons: string[];
  status: string;
  created_at: string;
}

export interface TwinTraceEvent {
  id: string;
  twin_id: string;
  run_id: string | null;
  scenario_id: string | null;
  actor_key: string;
  channel_code: string;
  command_name: string;
  validated_inputs: Record<string, unknown>;
  state_before: Record<string, unknown>;
  state_after: Record<string, unknown>;
  result_status: "success" | "rejected" | "idempotent_replay" | "error";
  error_code: string | null;
  error_message: string | null;
  correlation_id: string;
  causation_id: string | null;
  entity_refs: Record<string, unknown>;
  idempotency_key: string | null;
  created_at: string;
}

export interface CommandExecutionResult {
  trace_id: string;
  command_name: string;
  actor_key: string;
  channel_code: string;
  location_code: string;
  result_status: "success" | "rejected" | "idempotent_replay" | "error";
  error_code: string | null;
  error_message: string | null;
  state_before: Record<string, unknown>;
  state_after: Record<string, unknown>;
  entity_refs: Record<string, unknown>;
  data: Record<string, unknown>;
}

export interface ExecuteScenarioResponse {
  run_id: string;
  twin_id: string;
  scenario_name: string;
  concurrent_mode: boolean;
  total_commands: number;
  succeeded_commands: number;
  rejected_commands: number;
  replayed_commands: number;
  final_state_hash: string;
  actor_summaries: Array<{
    actor_key: string;
    channel_type: string;
    step_results: CommandExecutionResult[];
  }>;
}

export interface InvariantResultItem {
  id: string;
  invariant_id: string;
  category: string;
  status: "PASS" | "FAIL" | "NOT_APPLICABLE" | "UNVERIFIED" | "ERROR";
  severity: string;
  expected: string;
  actual: string;
  policy_version: string;
  entity_references: Array<Record<string, unknown>>;
  evidence_references: string[];
  evaluated_at: string;
}

export interface SimulationFindingItem {
  id: string;
  invariant_result_id: string;
  invariant_id: string;
  category: string;
  severity: string;
  finding_status: string;
  title: string;
  description: string;
  expected_result: string;
  actual_result: string;
  affected_entities: Array<Record<string, unknown>>;
  evidence_trace_ids: string[];
  reproduction_details: Record<string, unknown>;
  business_configuration_version_id: string;
  snapshot_id: string;
  created_at: string;
}

export interface AuditRunDetail {
  id: string;
  twin_id: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  policy_version_label: string;
  overall_status: "PASS" | "FAIL" | "UNVERIFIED";
  total_invariants: number;
  passed_count: number;
  failed_count: number;
  unverified_count: number;
  not_applicable_count: number;
  error_count: number;
  audited_at: string;
  invariant_results: InvariantResultItem[];
  findings: SimulationFindingItem[];
}

export type SimulationLifecycleStatus =
  | "draft"
  | "validating"
  | "queued"
  | "running"
  | "pausing"
  | "paused"
  | "cancelling"
  | "cancelled"
  | "completed"
  | "failed";

export interface SimulationConfigurationItem {
  id: string;
  name: string;
  campaign_version_id: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  channel_codes: string[];
  location_codes: string[];
  persona_ids: string[];
  scenario_ids: string[];
  journey_count: number;
  concurrency_level: number;
  max_total_steps: number;
  max_duration_seconds: number;
  seed: number;
  created_at: string;
}

export interface SimulationActorInstanceItem {
  id: string;
  scenario_id: string;
  persona_id: string | null;
  journey_index: number;
  actor_key: string;
  channel_type: string;
  location_code: string | null;
  status: string;
  steps_completed: number;
  total_steps: number;
  error_message: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface SimulationEventItem {
  id: string;
  simulation_run_id: string;
  event_type: string;
  status: string;
  message: string;
  payload: Record<string, unknown>;
  correlation_id: string;
  created_at: string;
}

export interface SimulationRunSummary {
  id: string;
  tenant_id: string;
  simulation_configuration_id: string;
  campaign_version_id: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  twin_id: string | null;
  audit_run_id: string | null;
  status: SimulationLifecycleStatus;
  seed: number;
  concurrency_level: number;
  total_journeys: number;
  active_journeys: number;
  completed_journeys: number;
  failed_journeys: number;
  transaction_count: number;
  succeeded_transactions: number;
  rejected_transactions: number;
  invariant_passed_count: number;
  invariant_failed_count: number;
  invariant_unverified_count: number;
  findings_by_severity: Record<string, number>;
  worker_id: string | null;
  retry_count: number;
  max_retries: number;
  last_error: string | null;
  idempotency_key: string | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SimulationRunDetail extends SimulationRunSummary {
  configuration: SimulationConfigurationItem;
  actors: SimulationActorInstanceItem[];
  events: SimulationEventItem[];
}

export interface FinancialExposureEstimate {
  is_estimate: boolean;
  disclaimer: string;
  currency: string;
  estimated_amount: string;
  formula: string;
  affected_transaction_count: number;
  unit_price_or_margin_basis: string;
  time_horizon: string;
  uncertainty: string;
  assumptions: string[];
}

export interface AiRootCauseExplanation {
  ai_assisted: boolean;
  invariant_status_immutable: boolean;
  provider: string;
  model_name: string;
  prompt_version: string;
  summary: string;
  confirmed_facts: string[];
  hypotheses: string[];
  cited_trace_ids: string[];
  remediation_options: string[];
}

export interface FindingHistoryEntry {
  id: string;
  finding_id: string;
  simulation_run_id: string | null;
  audit_run_id: string | null;
  event_type: string;
  previous_status: string | null;
  new_status: string | null;
  note: string | null;
  created_at: string;
}

export interface FindingDetail extends SimulationFindingItem {
  simulation_run_id: string | null;
  campaign_version_id: string | null;
  novelty_label: string;
  fingerprint: string | null;
  financial_exposure: FinancialExposureEstimate | null;
  ai_explanation: AiRootCauseExplanation | null;
  resolution_note: string | null;
  resolved_at: string | null;
  evidence_timeline: TwinTraceEvent[];
  history: FindingHistoryEntry[];
}

export interface ReadinessAssessment {
  id: string;
  tenant_id: string;
  simulation_run_id: string;
  campaign_version_id: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  decision: "READY" | "BLOCKED" | "INCONCLUSIVE";
  policy_version: string;
  blocking_finding_ids: string[];
  inconclusive_reasons: string[];
  coverage_summary: Record<string, unknown>;
  data_quality_summary: Record<string, unknown>;
  financial_exposure_summary: Record<string, unknown>;
  assessed_at: string;
}

export interface DashboardCampaignHistoryItem {
  simulation_run_id: string;
  campaign_name: string;
  campaign_version_id: string;
  business_configuration_version_id: string;
  status: string;
  readiness_decision: "READY" | "BLOCKED" | "INCONCLUSIVE" | null;
  total_journeys: number;
  completed_journeys: number;
  failed_journeys: number;
  transaction_count: number;
  invariant_passed_count: number;
  invariant_failed_count: number;
  invariant_unverified_count: number;
  created_at: string;
}

export interface DashboardVersionTrendItem {
  campaign_version_id: string;
  business_configuration_version_id: string;
  run_count: number;
  total_transactions: number;
  total_failed_invariants: number;
  open_findings: number;
  latest_decision: "READY" | "BLOCKED" | "INCONCLUSIVE" | null;
}

export interface BIDashboardResponse {
  tenant_id: string;
  latest_readiness: {
    assessment_id: string;
    simulation_run_id: string;
    decision: "READY" | "BLOCKED" | "INCONCLUSIVE";
    policy_version: string;
    assessed_at: string;
  } | null;
  total_runs: number;
  total_journeys: number;
  total_transactions: number;
  succeeded_transactions: number;
  rejected_transactions: number;
  invariant_coverage: {
    passed: number;
    failed: number;
    unverified: number;
  };
  findings_by_severity: Record<string, number>;
  affected_channels: Record<string, number>;
  affected_stores: Record<string, number>;
  estimated_exposure: {
    is_estimate: boolean;
    disclaimer: string;
    currency: string;
    total_estimated_exposure: string;
    supported_findings: number;
    missing_exposure_findings: number;
  };
  campaign_history: DashboardCampaignHistoryItem[];
  version_trends: DashboardVersionTrendItem[];
}

export interface ReportArtifact {
  id: string;
  report_id: string;
  format: "pdf" | "csv" | string;
  filename: string;
  content_type: string;
  content_sha256: string;
  byte_size: number;
  created_at: string;
}

export interface ReportSummary {
  id: string;
  tenant_id: string;
  simulation_run_id: string;
  readiness_assessment_id: string | null;
  campaign_version_id: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  title: string;
  report_hash: string;
  created_at: string;
}

export interface ReportPayload {
  generated_at: string;
  executive_summary: {
    campaign_name: string;
    simulation_run_id: string;
    run_status: string;
    decision: string;
    verdict: string;
    total_journeys: number;
    completed_journeys: number;
    failed_journeys: number;
    transaction_count: number;
    finding_count: number;
  };
  readiness_decision: {
    assessment_id: string | null;
    decision: string;
    policy_version: string;
    blocking_finding_ids: string[];
    inconclusive_reasons: string[];
  };
  snapshot_and_configuration_versions: {
    snapshot_id: string;
    snapshot_name: string;
    snapshot_status: string;
    snapshot_content_hash: string;
    business_configuration_version_id: string;
    business_configuration_version_number: number;
    business_configuration_hash: string;
    campaign_version_id: string;
    campaign_version_number: number;
    campaign_version_hash: string;
    seed: number;
  };
  test_coverage_and_limitations: {
    invariant_results?: Array<{
      invariant_id: string;
      status: string;
      severity: string;
      actual: string;
    }>;
    limitations: string[];
    [key: string]: unknown;
  };
  scenario_execution_results: Array<{
    actor_id: string;
    scenario_id: string;
    actor_key: string;
    channel_type: string;
    location_code: string | null;
    status: string;
    steps_completed: number;
    total_steps: number;
    error_message: string | null;
  }>;
  confirmed_findings: Array<{
    id: string;
    invariant_id: string;
    category: string;
    severity: string;
    finding_status: string;
    novelty_label: string;
    title: string;
    expected_result: string;
    actual_result: string;
    affected_entities: Record<string, unknown>;
    evidence_trace_ids: string[];
    reproduction_details: Record<string, unknown>;
    financial_exposure: Record<string, unknown> | null;
  }>;
  evidence_and_transaction_traces: Array<{
    id: string;
    actor_key: string;
    channel_code: string;
    command_name: string;
    result_status: string;
    error_code: string | null;
    correlation_id: string;
    created_at: string;
  }>;
  ai_root_cause_explanations: Array<
    AiRootCauseExplanation & {
      finding_id: string;
      invariant_id: string;
    }
  >;
  estimated_exposure_with_assumptions: {
    is_estimate: boolean;
    disclaimer: string;
    currency: string;
    total_estimated_exposure: string;
    time_horizon: string;
    assumptions: string[];
  };
  recommended_corrective_actions: string[];
  retest_history: Array<{
    id: string;
    finding_id: string;
    event_type: string;
    previous_status: string | null;
    new_status: string | null;
    note: string | null;
    created_at: string;
  }>;
}

export interface ReportDetail extends ReportSummary {
  report_payload: ReportPayload;
  artifacts: ReportArtifact[];
}
