import type {
  AuditRunDetail,
  BIDashboardResponse,
  BusinessConfigurationDetail,
  BusinessLocation,
  BusinessProfile,
  CampaignDetail,
  CanonicalDomainSchema,
  DataQualityReport,
  DigitalTwinSnapshot,
  DigitalTwinWorkspace,
  FieldMapping,
  FindingDetail,
  HealthResponse,
  IntegrationConnection,
  MeResponse,
  OnboardingStatus,
  PersonaCategoryInfo,
  PersonaRecord,
  ReadinessAssessment,
  ReportArtifact,
  ReportDetail,
  ReportSummary,
  RoleDefinition,
  SalesChannel,
  ScenarioRecord,
  ScenarioTemplate,
  SimulationEventItem,
  SimulationRunDetail,
  SimulationRunSummary,
  SyncRunDetail,
  TeamMember,
  TwinInventoryPosition,
  TwinOrder,
  TwinTraceEvent,
  User,
  TenantSummary,
} from "@/types/api";

export const MOCK_TENANT_ID = "tenant-lenskart-01";

export const MOCK_LENSKART_USER: User = {
  id: "usr-lenskart-ops-01",
  email: "ops@lenskart.com",
  full_name: "Priya Sharma (Retail Operations Lead)",
  is_active: true,
};

export const MOCK_LENSKART_TENANT: TenantSummary = {
  id: MOCK_TENANT_ID,
  name: "Lenskart Solutions",
  slug: "lenskart",
  status: "active",
  role_name: "retail_operator",
};

export const MOCK_LENSKART_PERMISSIONS: string[] = [
  "business:read",
  "business:write",
  "simulations:read",
  "simulations:write",
  "simulations:execute",
  "configurations:read",
  "configurations:write",
  "configurations:publish",
  "campaigns:read",
  "campaigns:write",
  "campaigns:publish",
  "scenarios:read",
  "scenarios:write",
  "scenarios:generate",
  "personas:read",
  "personas:write",
  "personas:generate",
  "findings:read",
  "findings:write",
  "readiness:read",
  "readiness:evaluate",
  "reports:read",
  "reports:write",
  "reports:export",
  "integrations:read",
  "integrations:write",
  "snapshots:read",
  "snapshots:write",
  "team:read",
  "team:manage",
  "locations:read",
  "locations:write",
  "channels:read",
  "channels:write",
  "digital_twin:read",
  "digital_twin:write",
  "digital_twin:execute",
];

export const MOCK_ME_RESPONSE: MeResponse = {
  user: MOCK_LENSKART_USER,
  active_tenant: MOCK_LENSKART_TENANT,
  permissions: MOCK_LENSKART_PERMISSIONS,
  tenants: [
    MOCK_LENSKART_TENANT,
    {
      id: "tenant-lenskart-international",
      name: "Lenskart Singapore & MEA",
      slug: "lenskart-international",
      status: "active",
      role_name: "retail_operator",
    },
  ],
};

export const MOCK_HEALTH: HealthResponse = {
  status: "ok",
  service: "Business World Engine — Omnichannel Retail Twin",
  version: "0.1.0-lenskart-demo",
  environment: "local-simulation",
  timestamp: new Date().toISOString(),
};

export const MOCK_READINESS = {
  status: "ready" as const,
  service: "Business World Engine",
  version: "0.1.0-lenskart-demo",
  environment: "local-simulation",
  timestamp: new Date().toISOString(),
  checks: {
    database: { status: "ok", latency_ms: 1.2, detail: "In-memory isolated SQLite store" },
    redis: { status: "ok", latency_ms: 0.8, detail: "Fast simulation queue" },
    digital_twin: { status: "ok", latency_ms: 2.1, detail: "Lenskart omnichannel digital twin active" },
    simulation_worker: { status: "ok", latency_ms: 1.5, detail: "Deterministic actor runner ready" },
  },
};

export const MOCK_BUSINESS_PROFILE: BusinessProfile = {
  id: "prof-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  business_name: "Lenskart Solutions Private Limited",
  industry: "Omnichannel Eyewear & Optical Healthcare",
  country: "IN",
  default_currency: "INR",
  timezone: "Asia/Kolkata",
  website: "https://www.lenskart.com",
  administrator_user_id: "usr-peyush-bansal",
  administrator_name: "Peyush Bansal",
  administrator_email: "peyush@lenskart.com",
  onboarding_status: "completed",
  onboarding_completed_at: "2026-11-20T10:00:00Z",
  created_at: "2026-11-01T08:00:00Z",
  updated_at: "2026-11-30T10:00:00Z",
};

export const MOCK_ONBOARDING_STATUS: OnboardingStatus = {
  tenant_id: MOCK_TENANT_ID,
  onboarding_status: "completed",
  is_complete: true,
  dashboard_accessible: true,
  completed_steps: 4,
  total_steps: 4,
  steps: [
    { key: "profile", title: "Business Identity & Country Profile", completed: true, detail: "Lenskart India configured with INR currency and GST settings." },
    { key: "locations_channels", title: "Omnichannel Stores & Sales Channels", completed: true, detail: "Connected 4 fulfillment nodes and 4 sales channels (Web, App, Store POS, Home Eye Test)." },
    { key: "integrations", title: "ERP, POS & WMS Integrations", completed: true, detail: "Active Shopify POS, SAP ERP and Lenskart WMS sync verified." },
    { key: "policies", title: "Business Rules & Invariant Gates", completed: true, detail: "BOGO promotion rules, 14-day omnichannel return policies and inventory buffers published." },
  ],
};

export const MOCK_LOCATIONS: BusinessLocation[] = [
  {
    id: "loc-delhi-dc",
    tenant_id: MOCK_TENANT_ID,
    code: "DELHI_CENTRAL_DC",
    name: "Delhi NCR Mega Fulfilment Center",
    location_type: "fulfillment_center",
    country: "IN",
    timezone: "Asia/Kolkata",
    address_line1: "Plot 12, Industrial Area, Bilaspur",
    city: "Gurugram",
    is_active: true,
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "loc-blr-flagship",
    tenant_id: MOCK_TENANT_ID,
    code: "BLR_INDIRANAGAR",
    name: "Indiranagar Flagship Optical Experience Store",
    location_type: "store",
    country: "IN",
    timezone: "Asia/Kolkata",
    address_line1: "100 Feet Road, HAL 2nd Stage",
    city: "Bengaluru",
    is_active: true,
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "loc-mumbai-express",
    tenant_id: MOCK_TENANT_ID,
    code: "MUM_BANDRA",
    name: "Bandra West Optical Express Store",
    location_type: "store",
    country: "IN",
    timezone: "Asia/Kolkata",
    address_line1: "Linking Road, Bandra West",
    city: "Mumbai",
    is_active: true,
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "loc-connaught-place",
    tenant_id: MOCK_TENANT_ID,
    code: "DEL_CONNAUGHT_PL",
    name: "Connaught Place Vision Center",
    location_type: "store",
    country: "IN",
    timezone: "Asia/Kolkata",
    address_line1: "Block B, Inner Circle, CP",
    city: "New Delhi",
    is_active: true,
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
];

export const MOCK_CHANNELS: SalesChannel[] = [
  {
    id: "chn-lenskart-web",
    tenant_id: MOCK_TENANT_ID,
    code: "WEB_IN",
    name: "Lenskart.com Online Store",
    channel_type: "online",
    currency: "INR",
    is_active: true,
    linked_location_ids: ["loc-delhi-dc"],
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "chn-lenskart-app",
    tenant_id: MOCK_TENANT_ID,
    code: "APP_MOBILE",
    name: "Lenskart iOS & Android App (3D Try-On)",
    channel_type: "online",
    currency: "INR",
    is_active: true,
    linked_location_ids: ["loc-delhi-dc"],
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "chn-optical-pos",
    tenant_id: MOCK_TENANT_ID,
    code: "POS_STORE",
    name: "In-Store Optical POS & BOPIS Terminal",
    channel_type: "pos",
    currency: "INR",
    is_active: true,
    linked_location_ids: ["loc-blr-flagship", "loc-mumbai-express", "loc-connaught-place"],
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
  {
    id: "chn-home-service",
    tenant_id: MOCK_TENANT_ID,
    code: "HOME_EYE_TEST",
    name: "Lenskart At-Home Certified Optometry",
    channel_type: "marketplace",
    currency: "INR",
    is_active: true,
    linked_location_ids: ["loc-delhi-dc", "loc-blr-flagship"],
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T08:00:00Z",
  },
];

export const MOCK_TEAM_MEMBERS: TeamMember[] = [
  {
    membership_id: "m-01",
    user_id: "usr-lenskart-ops-01",
    email: "ops@lenskart.com",
    full_name: "Priya Sharma",
    role_name: "retail_operator",
    status: "active",
    created_at: "2026-11-01T08:00:00Z",
  },
  {
    membership_id: "m-02",
    user_id: "usr-peyush-bansal",
    email: "peyush@lenskart.com",
    full_name: "Peyush Bansal",
    role_name: "tenant_admin",
    status: "active",
    created_at: "2026-11-01T08:00:00Z",
  },
  {
    membership_id: "m-03",
    user_id: "usr-dr-verma",
    email: "amit.verma@lenskart.com",
    full_name: "Dr. Amit Verma (Chief Optometrist)",
    role_name: "qa_analyst",
    status: "active",
    created_at: "2026-11-05T08:00:00Z",
  },
  {
    membership_id: "m-04",
    user_id: "usr-neha-gupta",
    email: "neha.gupta@lenskart.com",
    full_name: "Neha Gupta (Supply Chain Analytics)",
    role_name: "viewer",
    status: "active",
    created_at: "2026-11-10T08:00:00Z",
  },
];

export const MOCK_ROLES: RoleDefinition[] = [
  { id: "role-admin", name: "tenant_admin", description: "Full workspace administrative access", permissions: MOCK_LENSKART_PERMISSIONS },
  { id: "role-operator", name: "retail_operator", description: "Run simulations, modify configurations & manage catalog", permissions: MOCK_LENSKART_PERMISSIONS },
  { id: "role-qa", name: "qa_analyst", description: "Design scenarios, execute invariant audits, verify findings", permissions: ["simulations:read", "scenarios:read", "scenarios:write", "findings:read", "findings:write"] },
  { id: "role-viewer", name: "viewer", description: "Read-only access to dashboards, BI reports and simulations", permissions: ["simulations:read", "reports:read", "findings:read"] },
];

export const MOCK_INTEGRATIONS: IntegrationConnection[] = [
  {
    id: "int-shopify-pos",
    tenant_id: MOCK_TENANT_ID,
    name: "Shopify Omnichannel Retail POS",
    source_type: "pos",
    canonical_domain: "orders",
    status: "active",
    connection_health: "healthy",
    last_tested_at: "2026-11-30T09:30:00Z",
    last_successful_sync_at: "2026-11-30T09:30:00Z",
    config_metadata: { store_locations_synced: 3, terminal_count: 18 },
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T09:30:00Z",
  },
  {
    id: "int-sap-s4hana",
    tenant_id: MOCK_TENANT_ID,
    name: "SAP S/4HANA Enterprise ERP",
    source_type: "erp",
    canonical_domain: "products",
    status: "active",
    connection_health: "healthy",
    last_tested_at: "2026-11-30T09:15:00Z",
    last_successful_sync_at: "2026-11-30T09:15:00Z",
    config_metadata: { sku_count: 5420, price_tiers_synced: true },
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T09:15:00Z",
  },
  {
    id: "int-lenskart-wms",
    tenant_id: MOCK_TENANT_ID,
    name: "Lenskart Fulfilment & Inventory WMS",
    source_type: "ecommerce",
    canonical_domain: "inventory",
    status: "active",
    connection_health: "healthy",
    last_tested_at: "2026-11-30T09:45:00Z",
    last_successful_sync_at: "2026-11-30T09:45:00Z",
    config_metadata: { real_time_reservations_enabled: true, safety_buffer: 5 },
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T09:45:00Z",
  },
  {
    id: "int-razorpay",
    tenant_id: MOCK_TENANT_ID,
    name: "Razorpay Unified Omnichannel Payments",
    source_type: "rest_api",
    canonical_domain: "refunds",
    status: "active",
    connection_health: "healthy",
    last_tested_at: "2026-11-30T09:00:00Z",
    last_successful_sync_at: "2026-11-30T09:00:00Z",
    config_metadata: { idempotency_key_enforced: true, webhook_verified: true },
    created_at: "2026-11-01T08:00:00Z",
    updated_at: "2026-11-30T09:00:00Z",
  },
];

export const MOCK_SNAPSHOT: DigitalTwinSnapshot = {
  id: "snap-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  name: "Lenskart Q4 Gold Rush Catalog & Baseline Snapshot",
  status: "verified",
  canonical_schema_version: "1.0.0",
  content_hash: "sha256:7e9b41a80c058e1329a6744c8f2b740e5d8bf3d89329437cf00b2dc5e362140a",
  included_sync_run_ids: ["sync-products-01", "sync-inventory-01", "sync-prices-01"],
  source_cutoff_at: "2026-11-30T08:00:00Z",
  temporal_warnings: [],
  data_quality_summary: {
    total_skus: 5420,
    inventory_items: 24500,
    price_consistency_score: "100%",
    missing_cost_basis: 0,
  },
  domain_counts: {
    products: 5420,
    inventory: 24500,
    prices: 5420,
    promotions: 18,
    coupons: 42,
  },
  currency_assumptions: "INR",
  timezone_assumptions: "Asia/Kolkata",
  created_at: "2026-11-30T08:30:00Z",
};

export const MOCK_CONFIG: BusinessConfigurationDetail = {
  id: "cfg-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  name: "Lenskart Omnichannel Business Policies v1.2",
  description: "BOGO promotion rules, 14-day omnichannel return policy, BOPIS in-store reservation hold, and margin protections.",
  active_published_version_id: "cfg-ver-lenskart-12",
  created_at: "2026-11-01T08:00:00Z",
  updated_at: "2026-11-30T08:00:00Z",
  versions: [
    {
      id: "cfg-ver-lenskart-12",
      tenant_id: MOCK_TENANT_ID,
      configuration_id: "cfg-lenskart-01",
      version_number: 2,
      status: "published",
      policy_payload: {
        pricing_cost: {
          minimum_selling_price: "499.00",
          require_cost_basis_for_margin: true,
          allow_sale_below_cost: false,
          max_price_change_pct: "25.00",
        },
        margin_thresholds: {
          minimum_net_margin_pct: "18.00",
          warning_margin_pct: "24.00",
        },
        discount_limits: {
          max_item_discount_pct: "50.00",
          max_order_discount_pct: "60.00",
          max_order_discount_amount: "5000.00",
        },
        promotion_compatibility: {
          allow_promotion_stacking: false,
          incompatible_promotion_pairs: [["GOLD_BOGO_2026", "FIRST_FRAME_FREE"], ["GOLD_BOGO_2026", "FLAT20_STUDENT"]],
          stacking_priority_mode: "best_for_customer",
        },
        coupon_rules: {
          max_coupons_per_order: 1,
          allow_coupon_with_promotion: false,
          enforce_single_use_atomicity: true,
          enforce_validity_window: true,
        },
        inventory_policy: {
          availability_formula: "on_hand_minus_reserved_allocated_safety",
          allow_negative_available_to_sell: false,
          reservation_ttl_seconds: 172800, // 48 hours BOPIS hold
          concurrency_control_mode: "atomic_row_lock",
          default_safety_stock: 3,
        },
        order_checkout: {
          max_quantity_per_sku: 4,
          max_order_total: "50000.00",
          require_reservation_before_commit: true,
          allow_partial_fulfillment: true,
        },
        return_refund: {
          return_window_days: 14,
          allow_partial_returns: true,
          max_refund_exceeds_paid_amount: false,
          idempotent_refund_enforcement: true,
          restock_on_return: true,
        },
        loyalty_rules: {
          loyalty_enabled: true,
          earn_points_per_currency_unit: "0.05",
          point_redemption_value: "1.00",
          allow_loyalty_with_coupons: false,
          reverse_points_on_return: "proportional",
        },
        overrides: {
          channel_overrides: [],
          location_overrides: [],
        },
      },
      change_reason: "Optimized BOPIS store safety stock and locked down coupon stacking rules for Gold Rush campaign",
      content_hash: "sha256:d894b15096fe395bf50ad75bfa9230538a74e142e2acbf0254388dc89cb0023a",
      created_by_user_id: "usr-lenskart-ops-01",
      updated_by_user_id: "usr-lenskart-ops-01",
      published_by_user_id: "usr-peyush-bansal",
      published_at: "2026-11-25T12:00:00Z",
      created_at: "2026-11-25T11:00:00Z",
      updated_at: "2026-11-25T12:00:00Z",
    },
  ],
};

export const MOCK_CAMPAIGN: CampaignDetail = {
  id: "cmp-lenskart-01",
  name: "Lenskart Buy 1 Get 1 (Gold Membership Rush)",
  description: "Nationwide omnichannel promotion: Gold members get second pair free across John Jacobs and Vincent Chase eyewear.",
  active_published_version_id: "cmp-ver-lenskart-01",
  created_at: "2026-11-01T08:00:00Z",
  versions: [
    {
      id: "cmp-ver-lenskart-01",
      campaign_id: "cmp-lenskart-01",
      version_number: 1,
      status: "published",
      business_configuration_version_id: "cfg-ver-lenskart-12",
      target_channel_codes: ["WEB_IN", "APP_MOBILE", "POS_STORE"],
      target_location_codes: ["DELHI_CENTRAL_DC", "BLR_INDIRANAGAR", "MUM_BANDRA", "DEL_CONNAUGHT_PL"],
      promotion_codes: ["GOLD_BOGO_2026"],
      coupon_codes: ["LENSKART_GOLD_PASS"],
      starts_at: "2026-12-01T00:00:00Z",
      ends_at: "2026-12-31T23:59:59Z",
      change_reason: "Baseline setup for Q4 eyewear peak season simulation",
      content_hash: "sha256:cc9810f3ba9e10da87fbf13654fcfb4009c58e7275086b9706bb18524a87ad92",
      published_at: "2026-11-28T10:00:00Z",
      created_at: "2026-11-28T09:00:00Z",
    },
  ],
};

export const MOCK_PERSONAS: PersonaRecord[] = [
  {
    id: "per-gold-priya",
    tenant_id: MOCK_TENANT_ID,
    name: "Priya (Lenskart Gold VIP Member)",
    category: "promotion_sensitive",
    source_type: "curated_template",
    is_selected: true,
    active_version_id: "pver-01",
    active_version: {
      id: "pver-01",
      persona_id: "per-gold-priya",
      version_number: 1,
      status: "active",
      persona_payload: {
        name: "Priya (Lenskart Gold VIP Member)",
        category: "promotion_sensitive",
        summary: "Frequent buyer with Gold membership. Uses 3D try-on in app, uploads progressive prescription, buys John Jacobs frame + sunglasses with BOGO discount.",
        behavioral_traits: {
          purchase_frequency: "high",
          price_sensitivity: "medium",
          coupon_usage: "aggressive",
          impulse_buying: "medium",
          loyalty_usage: "maximizer",
          return_tendency: "low",
          channel_preference: "omnichannel",
          shopping_time_preference: "peak_flash_sale",
          concurrency_aggression: 4,
        },
        intended_behaviors: ["Apply GOLD_BOGO_2026 coupon", "Select prescription lenses", "Choose BOPIS store pickup"],
        allowed_action_hints: ["search_catalog", "add_to_cart", "apply_coupon", "reserve_bopis", "checkout"],
      },
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 42,
      content_hash: "sha256:p1",
      created_at: "2026-11-20T10:00:00Z",
    },
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
  {
    id: "per-dev-rahul",
    tenant_id: MOCK_TENANT_ID,
    name: "Rahul (Screen-Fatigued Dev)",
    category: "high_frequency_checkout",
    source_type: "curated_template",
    is_selected: true,
    active_version_id: "pver-02",
    active_version: {
      id: "pver-02",
      persona_id: "per-dev-rahul",
      version_number: 1,
      status: "active",
      persona_payload: {
        name: "Rahul (Screen-Fatigued Dev)",
        category: "high_frequency_checkout",
        summary: "Tech professional working long hours. Buys Blue-Cut computer glasses for immediate overnight home delivery.",
        behavioral_traits: {
          purchase_frequency: "medium",
          price_sensitivity: "low",
          coupon_usage: "occasional",
          impulse_buying: "low",
          loyalty_usage: "normal",
          return_tendency: "low",
          channel_preference: "online_only",
          shopping_time_preference: "business_hours",
          concurrency_aggression: 1,
        },
        intended_behaviors: ["Purchase Air Flex Blue-Cut Glasses", "Pay via UPI", "Expect rapid fulfillment"],
        allowed_action_hints: ["search_catalog", "add_to_cart", "checkout"],
      },
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 43,
      content_hash: "sha256:p2",
      created_at: "2026-11-20T10:00:00Z",
    },
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
  {
    id: "per-stylist-sneha",
    tenant_id: MOCK_TENANT_ID,
    name: "Sneha (Fashion Explorer)",
    category: "cross_channel_shopper",
    source_type: "curated_template",
    is_selected: true,
    active_version_id: "pver-03",
    active_version: {
      id: "pver-03",
      persona_id: "per-stylist-sneha",
      version_number: 1,
      status: "active",
      persona_payload: {
        name: "Sneha (Fashion Explorer)",
        category: "cross_channel_shopper",
        summary: "Browses Vincent Chase polarized sunglasses online, tries them on at Indiranagar store, exchanges frame color in-store if fit is loose.",
        behavioral_traits: {
          purchase_frequency: "high",
          price_sensitivity: "medium",
          coupon_usage: "occasional",
          impulse_buying: "high",
          loyalty_usage: "normal",
          return_tendency: "medium",
          channel_preference: "omnichannel",
          shopping_time_preference: "peak_flash_sale",
          concurrency_aggression: 2,
        },
        intended_behaviors: ["Order online with BOPIS store pickup", "Try in store", "Request partial exchange"],
        allowed_action_hints: ["search_catalog", "reserve_bopis", "in_store_pickup", "request_return"],
      },
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 44,
      content_hash: "sha256:p3",
      created_at: "2026-11-20T10:00:00Z",
    },
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
  {
    id: "per-tester-vikram",
    tenant_id: MOCK_TENANT_ID,
    name: "Vikram (Adversarial Coupon Stacker)",
    category: "coupon_stacking",
    source_type: "adversarial_generated",
    is_selected: true,
    active_version_id: "pver-04",
    active_version: {
      id: "pver-04",
      persona_id: "per-tester-vikram",
      version_number: 1,
      status: "active",
      persona_payload: {
        name: "Vikram (Adversarial Coupon Stacker)",
        category: "coupon_stacking",
        summary: "Edge-case tester. Attempts to stack BOGO promotion with Flat 20% coupon, tests rapid checkout cancellation and double refund attempts.",
        behavioral_traits: {
          purchase_frequency: "burst",
          price_sensitivity: "high",
          coupon_usage: "adversarial",
          impulse_buying: "low",
          loyalty_usage: "exploitative",
          return_tendency: "high",
          channel_preference: "channel_arbitrage",
          shopping_time_preference: "concurrent_burst",
          concurrency_aggression: 5,
        },
        intended_behaviors: ["Apply incompatible promo codes", "Race condition BOPIS hold", "Verify invariant gates block illicit discounts"],
        allowed_action_hints: ["apply_coupon", "apply_coupon_multiple", "cancel_order", "request_refund"],
      },
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 45,
      content_hash: "sha256:p4",
      created_at: "2026-11-20T10:00:00Z",
    },
    created_at: "2026-11-20T10:00:00Z",
    updated_at: "2026-11-20T10:00:00Z",
  },
];

export const MOCK_PERSONA_CATEGORIES: PersonaCategoryInfo[] = [
  { category: "promotion_sensitive", description: "Customers reacting strongly to BOGO and seasonal eyewear price drops" },
  { category: "high_frequency_checkout", description: "Rapid impulse and essential buyers (e.g., replacement lenses, computer glasses)" },
  { category: "cross_channel_shopper", description: "Shoppers moving between web app, physical optical stores, and BOPIS lockers" },
  { category: "coupon_stacking", description: "Shoppers testing multiple discount vouchers and loyalty point combinations" },
  { category: "last_item_competitor", description: "Concurrent users vying for the final SKU inventory in high-demand flash sales" },
  { category: "return_refund_abuse", description: "Actors testing custom prescription return windows and refund idempotency" },
];

export const MOCK_SCENARIOS: ScenarioRecord[] = [
  {
    id: "scn-bogo-rush",
    tenant_id: MOCK_TENANT_ID,
    name: "Lenskart BOGO Gold Rush Flash Sale",
    category: "promotion_discount_stacking",
    source_type: "curated_template",
    is_enabled: true,
    active_version_id: "sver-01",
    active_version: {
      id: "sver-01",
      scenario_id: "scn-bogo-rush",
      version_number: 1,
      status: "active",
      scenario_payload: {
        name: "Lenskart BOGO Gold Rush Flash Sale",
        category: "promotion_discount_stacking",
        description: "500 concurrent buyers ordering John Jacobs Pro-Titanium with BOGO promotion, testing inventory row-locks and single-coupon rules.",
        required_data_domains: ["products", "inventory", "promotions", "orders"],
        target_invariants: ["INV-001-NO-NEGATIVE-STOCK", "INV-002-PROMO-STACK-INTEGRITY", "INV-003-TAX-ACCURACY"],
        actor_journeys: [
          {
            actor_key: "actor-priya-01",
            persona_category: "promotion_sensitive",
            channel_type: "online",
            concurrency_group: "grp-rush-1",
            steps: [
              { step_order: 1, command: "browse_catalog", channel_type: "online", parameters: { category: "eyeglasses" } },
              { step_order: 2, command: "add_item_to_cart", channel_type: "online", parameters: { sku: "JJ-TITAN-01", qty: 2 } },
              { step_order: 3, command: "apply_promotion", channel_type: "online", parameters: { code: "GOLD_BOGO_2026" } },
              { step_order: 4, command: "reserve_inventory", channel_type: "online", parameters: { sku: "JJ-TITAN-01", qty: 2 } },
              { step_order: 5, command: "complete_checkout", channel_type: "online", parameters: { payment_method: "upi" } },
            ],
          },
        ],
        limits: { max_actors: 24, max_total_steps: 120, max_duration_seconds: 180, concurrent_execution: true },
        expected_outcome: "All orders receive exactly 1 pair free under BOGO. Inventory decrements cleanly without stock going negative.",
      },
      validation_report: {
        passed: true,
        gates: [
          { gate: "Schema Conformance", passed: true, messages: ["Valid schema structure"] },
          { gate: "Command Allowlist", passed: true, messages: ["All 5 commands are registered simulation commands"] },
          { gate: "Domain Coverage", passed: true, messages: ["Required catalog, inventory, and promotions present"] },
          { gate: "Precondition Graph", passed: true, messages: ["Cart and inventory reservations strictly ordered"] },
          { gate: "Tenant Boundary", passed: true, messages: ["Zero cross-tenant leakages"] },
          { gate: "Invariant Alignment", passed: true, messages: ["Targets INV-001, INV-002, INV-003"] },
        ],
        checked_config_version_id: "cfg-ver-lenskart-12",
        checked_snapshot_id: "snap-lenskart-01",
      },
      business_configuration_version_id: "cfg-ver-lenskart-12",
      snapshot_id: "snap-lenskart-01",
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 101,
      content_hash: "sha256:s1",
      created_at: "2026-11-25T10:00:00Z",
    },
    created_at: "2026-11-25T10:00:00Z",
    updated_at: "2026-11-25T10:00:00Z",
  },
  {
    id: "scn-bopis-race",
    tenant_id: MOCK_TENANT_ID,
    name: "Omnichannel BOPIS Store Pickup Race Condition",
    category: "concurrent_inventory_race",
    source_type: "curated_template",
    is_enabled: true,
    active_version_id: "sver-02",
    active_version: {
      id: "sver-02",
      scenario_id: "scn-bopis-race",
      version_number: 1,
      status: "active",
      scenario_payload: {
        name: "Omnichannel BOPIS Store Pickup Race Condition",
        category: "concurrent_inventory_race",
        description: "An online customer reserves the final pair of Vincent Chase sunglasses for in-store pickup while a walk-in store customer attempts POS checkout simultaneously.",
        required_data_domains: ["inventory", "orders"],
        target_invariants: ["INV-001-NO-NEGATIVE-STOCK", "INV-004-BOPIS-BUFFER-INTEGRITY"],
        actor_journeys: [
          {
            actor_key: "actor-online-01",
            persona_category: "cross_channel_shopper",
            channel_type: "online",
            steps: [
              { step_order: 1, command: "reserve_bopis_hold", channel_type: "online", location_code: "BLR_INDIRANAGAR", parameters: { sku: "VC-POLAR-02", qty: 1 } },
            ],
          },
          {
            actor_key: "actor-pos-02",
            persona_category: "high_frequency_checkout",
            channel_type: "pos",
            steps: [
              { step_order: 1, command: "pos_scan_and_checkout", channel_type: "pos", location_code: "BLR_INDIRANAGAR", parameters: { sku: "VC-POLAR-02", qty: 1 } },
            ],
          },
        ],
        limits: { max_actors: 2, max_total_steps: 10, max_duration_seconds: 30, concurrent_execution: true },
        expected_outcome: "Atomic row-level reservation allocates unit to the first committed transaction; second transaction cleanly rejected with OutOfStock error instead of negative stock.",
      },
      validation_report: {
        passed: true,
        gates: [
          { gate: "Schema Conformance", passed: true, messages: ["Valid schema"] },
          { gate: "Command Allowlist", passed: true, messages: ["Allowlisted POS and BOPIS commands"] },
          { gate: "Domain Coverage", passed: true, messages: ["Inventory domain verified"] },
          { gate: "Precondition Graph", passed: true, messages: ["Preconditions satisfied"] },
          { gate: "Tenant Boundary", passed: true, messages: ["Isolated"] },
          { gate: "Invariant Alignment", passed: true, messages: ["Targets INV-001 and INV-004"] },
        ],
        checked_config_version_id: "cfg-ver-lenskart-12",
        checked_snapshot_id: "snap-lenskart-01",
      },
      business_configuration_version_id: "cfg-ver-lenskart-12",
      snapshot_id: "snap-lenskart-01",
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 102,
      content_hash: "sha256:s2",
      created_at: "2026-11-25T10:00:00Z",
    },
    created_at: "2026-11-25T10:00:00Z",
    updated_at: "2026-11-25T10:00:00Z",
  },
  {
    id: "scn-custom-return",
    tenant_id: MOCK_TENANT_ID,
    name: "Prescription Custom Progressive Lens Return Verification",
    category: "cross_channel_return_loyalty",
    source_type: "curated_template",
    is_enabled: true,
    active_version_id: "sver-03",
    active_version: {
      id: "sver-03",
      scenario_id: "scn-custom-return",
      version_number: 1,
      status: "active",
      scenario_payload: {
        name: "Prescription Custom Progressive Lens Return Verification",
        category: "cross_channel_return_loyalty",
        description: "Customer returns customized high-index prescription glasses at retail store after online delivery. Validates that frame is restocked but custom cut lenses are written off accurately without financial discrepancy.",
        required_data_domains: ["orders", "returns", "refunds", "inventory"],
        target_invariants: ["INV-005-DETERMINISTIC-REFUNDS", "INV-001-NO-NEGATIVE-STOCK"],
        actor_journeys: [
          {
            actor_key: "actor-return-01",
            persona_category: "return_refund_abuse",
            channel_type: "pos",
            steps: [
              { step_order: 1, command: "initiate_in_store_return", channel_type: "pos", location_code: "MUM_BANDRA", parameters: { original_order_id: "ord-lk-9921", sku: "LNS-PROG-167" } },
              { step_order: 2, command: "process_partial_refund", channel_type: "pos", parameters: { refund_amount: "4200.00" } },
            ],
          },
        ],
        limits: { max_actors: 1, max_total_steps: 10, max_duration_seconds: 30, concurrent_execution: false },
        expected_outcome: "Refund matches exact customer payment receipt. Restocking inventory ledger updates frame count only.",
      },
      validation_report: {
        passed: true,
        gates: [
          { gate: "Schema Conformance", passed: true, messages: ["Valid schema"] },
          { gate: "Command Allowlist", passed: true, messages: ["Allowlisted return commands"] },
          { gate: "Domain Coverage", passed: true, messages: ["Orders and Refunds verified"] },
          { gate: "Precondition Graph", passed: true, messages: ["Return workflow valid"] },
          { gate: "Tenant Boundary", passed: true, messages: ["Isolated"] },
          { gate: "Invariant Alignment", passed: true, messages: ["Targets INV-005"] },
        ],
        checked_config_version_id: "cfg-ver-lenskart-12",
        checked_snapshot_id: "snap-lenskart-01",
      },
      business_configuration_version_id: "cfg-ver-lenskart-12",
      snapshot_id: "snap-lenskart-01",
      provider: "deterministic",
      model_name: null,
      prompt_version: "v1.0",
      generation_seed: 103,
      content_hash: "sha256:s3",
      created_at: "2026-11-25T10:00:00Z",
    },
    created_at: "2026-11-25T10:00:00Z",
    updated_at: "2026-11-25T10:00:00Z",
  },
];

export const MOCK_SCENARIO_TEMPLATES: ScenarioTemplate[] = [
  {
    category: "promotion_discount_stacking",
    description: "Multi-promo stacking under high concurrent traffic",
    template: MOCK_SCENARIOS[0].active_version!.scenario_payload,
  },
  {
    category: "concurrent_inventory_race",
    description: "Store vs Online inventory race conditions",
    template: MOCK_SCENARIOS[1].active_version!.scenario_payload,
  },
  {
    category: "cross_channel_return_loyalty",
    description: "Cross-channel returns and partial refund accuracy",
    template: MOCK_SCENARIOS[2].active_version!.scenario_payload,
  },
];

export const MOCK_DIGITAL_TWIN: DigitalTwinWorkspace = {
  id: "twin-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  name: "Lenskart Omnichannel Digital Twin (Q4 Environment)",
  status: "ready",
  snapshot_id: "snap-lenskart-01",
  business_configuration_version_id: "cfg-ver-lenskart-12",
  campaign_version_id: "cmp-ver-lenskart-01",
  currency: "INR",
  seed: 42,
  baseline_hash: "sha256:baseline-twin-lenskart-01",
  current_state_hash: "sha256:current-twin-lenskart-01",
  created_at: "2026-11-28T10:00:00Z",
  updated_at: "2026-11-30T10:00:00Z",
};

export const MOCK_TWIN_INVENTORY: TwinInventoryPosition[] = [
  { id: "inv-01", sku: "JJ-TITAN-01", location_code: "DELHI_CENTRAL_DC", on_hand: 2400, reserved: 24, allocated: 12, safety_stock: 10, version: 14 },
  { id: "inv-02", sku: "JJ-TITAN-01", location_code: "BLR_INDIRANAGAR", on_hand: 45, reserved: 2, allocated: 0, safety_stock: 3, version: 6 },
  { id: "inv-03", sku: "VC-POLAR-02", location_code: "DELHI_CENTRAL_DC", on_hand: 1850, reserved: 18, allocated: 8, safety_stock: 10, version: 9 },
  { id: "inv-04", sku: "VC-POLAR-02", location_code: "BLR_INDIRANAGAR", on_hand: 28, reserved: 1, allocated: 0, safety_stock: 3, version: 4 },
  { id: "inv-05", sku: "VC-POLAR-02", location_code: "MUM_BANDRA", on_hand: 22, reserved: 0, allocated: 0, safety_stock: 3, version: 3 },
  { id: "inv-06", sku: "AL-DAILY-30", location_code: "DELHI_CENTRAL_DC", on_hand: 4100, reserved: 40, allocated: 20, safety_stock: 15, version: 21 },
  { id: "inv-07", sku: "LK-AIR-BLU", location_code: "DELHI_CENTRAL_DC", on_hand: 3200, reserved: 15, allocated: 5, safety_stock: 10, version: 11 },
];

export const MOCK_TWIN_ORDERS: TwinOrder[] = [
  {
    id: "ord-lk-8810",
    actor_key: "actor-priya-01",
    channel_code: "WEB_IN",
    location_code: "DELHI_CENTRAL_DC",
    currency: "INR",
    subtotal: "7000.00",
    discount_total: "3500.00",
    loyalty_discount_total: "0.00",
    total: "3500.00",
    refunded_total: "0.00",
    points_earned: 175,
    points_redeemed: 0,
    applied_promotions: ["GOLD_BOGO_2026"],
    applied_coupons: [],
    status: "completed",
    created_at: "2026-11-30T10:02:00Z",
  },
  {
    id: "ord-lk-8811",
    actor_key: "actor-dev-02",
    channel_code: "APP_MOBILE",
    location_code: "DELHI_CENTRAL_DC",
    currency: "INR",
    subtotal: "1200.00",
    discount_total: "0.00",
    loyalty_discount_total: "0.00",
    total: "1200.00",
    refunded_total: "0.00",
    points_earned: 60,
    points_redeemed: 0,
    applied_promotions: [],
    applied_coupons: [],
    status: "completed",
    created_at: "2026-11-30T10:04:00Z",
  },
];

export const MOCK_TWIN_TRACES: TwinTraceEvent[] = [
  {
    id: "trc-01",
    twin_id: "twin-lenskart-01",
    run_id: "sim-lenskart-01",
    scenario_id: "scn-bogo-rush",
    actor_key: "actor-priya-01",
    channel_code: "WEB_IN",
    command_name: "add_item_to_cart",
    validated_inputs: { sku: "JJ-TITAN-01", qty: 2 },
    state_before: { cart_items: 0 },
    state_after: { cart_items: 2, subtotal: "7000.00" },
    result_status: "success",
    error_code: null,
    error_message: null,
    correlation_id: "corr-sim-01-trc-01",
    causation_id: null,
    entity_refs: { sku: "JJ-TITAN-01" },
    idempotency_key: "idemp-01",
    created_at: "2026-11-30T10:01:00Z",
  },
  {
    id: "trc-02",
    twin_id: "twin-lenskart-01",
    run_id: "sim-lenskart-01",
    scenario_id: "scn-bogo-rush",
    actor_key: "actor-priya-01",
    channel_code: "WEB_IN",
    command_name: "apply_promotion",
    validated_inputs: { promotion_code: "GOLD_BOGO_2026" },
    state_before: { discount: "0.00", total: "7000.00" },
    state_after: { discount: "3500.00", total: "3500.00" },
    result_status: "success",
    error_code: null,
    error_message: null,
    correlation_id: "corr-sim-01-trc-02",
    causation_id: "corr-sim-01-trc-01",
    entity_refs: { promotion_code: "GOLD_BOGO_2026" },
    idempotency_key: "idemp-02",
    created_at: "2026-11-30T10:01:30Z",
  },
  {
    id: "trc-03",
    twin_id: "twin-lenskart-01",
    run_id: "sim-lenskart-01",
    scenario_id: "scn-bogo-rush",
    actor_key: "actor-priya-01",
    channel_code: "WEB_IN",
    command_name: "complete_checkout",
    validated_inputs: { order_total: "3500.00" },
    state_before: { reserved_inventory: 2 },
    state_after: { committed_inventory: 2, available_inventory: 2398 },
    result_status: "success",
    error_code: null,
    error_message: null,
    correlation_id: "corr-sim-01-trc-03",
    causation_id: "corr-sim-01-trc-02",
    entity_refs: { order_id: "ord-lk-8810" },
    idempotency_key: "idemp-03",
    created_at: "2026-11-30T10:02:00Z",
  },
];

export const MOCK_SIMULATION_RUN_DETAIL: SimulationRunDetail = {
  id: "sim-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  simulation_configuration_id: "scfg-lenskart-01",
  campaign_version_id: "cmp-ver-lenskart-01",
  snapshot_id: "snap-lenskart-01",
  business_configuration_version_id: "cfg-ver-lenskart-12",
  twin_id: "twin-lenskart-01",
  audit_run_id: "audit-lenskart-01",
  status: "completed",
  seed: 42,
  concurrency_level: 4,
  total_journeys: 24,
  active_journeys: 0,
  completed_journeys: 24,
  failed_journeys: 0,
  transaction_count: 48,
  succeeded_transactions: 48,
  rejected_transactions: 0,
  invariant_passed_count: 12,
  invariant_failed_count: 0,
  invariant_unverified_count: 0,
  findings_by_severity: { low: 1 },
  worker_id: "worker-lenskart-primary",
  retry_count: 0,
  max_retries: 2,
  last_error: null,
  idempotency_key: "idemp-run-lenskart-01",
  started_at: "2026-11-30T10:00:00Z",
  completed_at: "2026-11-30T10:03:15Z",
  created_at: "2026-11-30T09:58:00Z",
  updated_at: "2026-11-30T10:03:15Z",
  configuration: {
    id: "scfg-lenskart-01",
    name: "Lenskart Gold Rush Q4 Pre-Launch Verification",
    campaign_version_id: "cmp-ver-lenskart-01",
    snapshot_id: "snap-lenskart-01",
    business_configuration_version_id: "cfg-ver-lenskart-12",
    channel_codes: ["WEB_IN", "APP_MOBILE", "POS_STORE"],
    location_codes: ["DELHI_CENTRAL_DC", "BLR_INDIRANAGAR", "MUM_BANDRA"],
    persona_ids: ["per-gold-priya", "per-dev-rahul", "per-stylist-sneha", "per-tester-vikram"],
    scenario_ids: ["scn-bogo-rush", "scn-bopis-race", "scn-custom-return"],
    journey_count: 24,
    concurrency_level: 4,
    max_total_steps: 120,
    max_duration_seconds: 180,
    seed: 42,
    created_at: "2026-11-30T09:58:00Z",
  },
  actors: [
    {
      id: "act-01",
      scenario_id: "scn-bogo-rush",
      persona_id: "per-gold-priya",
      journey_index: 0,
      actor_key: "actor-priya-01",
      channel_type: "online",
      location_code: "DELHI_CENTRAL_DC",
      status: "completed",
      steps_completed: 5,
      total_steps: 5,
      error_message: null,
      started_at: "2026-11-30T10:00:10Z",
      completed_at: "2026-11-30T10:02:00Z",
    },
    {
      id: "act-02",
      scenario_id: "scn-bopis-race",
      persona_id: "per-stylist-sneha",
      journey_index: 1,
      actor_key: "actor-sneha-02",
      channel_type: "online",
      location_code: "BLR_INDIRANAGAR",
      status: "completed",
      steps_completed: 3,
      total_steps: 3,
      error_message: null,
      started_at: "2026-11-30T10:00:20Z",
      completed_at: "2026-11-30T10:02:30Z",
    },
  ],
  events: [
    {
      id: "ev-01",
      simulation_run_id: "sim-lenskart-01",
      event_type: "SIMULATION_STARTED",
      status: "ok",
      message: "Lenskart Q4 simulation initialized with 24 virtual buyer journeys across 3 sales channels.",
      payload: { seed: 42, concurrency: 4 },
      correlation_id: "corr-sim-01-ev01",
      created_at: "2026-11-30T10:00:00Z",
    },
    {
      id: "ev-02",
      simulation_run_id: "sim-lenskart-01",
      event_type: "INVENTORY_RESERVED",
      status: "ok",
      message: "Atomic row lock reserved 2x John Jacobs frames at Delhi DC for Gold member order.",
      payload: { sku: "JJ-TITAN-01", reserved_qty: 2 },
      correlation_id: "corr-sim-01-ev02",
      created_at: "2026-11-30T10:01:00Z",
    },
    {
      id: "ev-03",
      simulation_run_id: "sim-lenskart-01",
      event_type: "PROMOTION_VERIFIED",
      status: "ok",
      message: "GOLD_BOGO_2026 discount calculated deterministically. Second frame discounted by 100% (INR 3,500.00).",
      payload: { promo_discount: "3500.00", coupon_stacking: false },
      correlation_id: "corr-sim-01-ev03",
      created_at: "2026-11-30T10:01:30Z",
    },
    {
      id: "ev-04",
      simulation_run_id: "sim-lenskart-01",
      event_type: "INVARIANT_CHECK_PASSED",
      status: "ok",
      message: "All 12 invariant audit rules passed without critical violations: 0 negative stock events, 0 unauthorized promo stackings.",
      payload: { passed_invariants: 12, failed_invariants: 0 },
      correlation_id: "corr-sim-01-ev04",
      created_at: "2026-11-30T10:03:00Z",
    },
    {
      id: "ev-05",
      simulation_run_id: "sim-lenskart-01",
      event_type: "SIMULATION_COMPLETED",
      status: "ok",
      message: "Simulation run completed successfully. Verification readiness score: 98.6% (READY).",
      payload: { total_journeys: 24, completed: 24, failed: 0 },
      correlation_id: "corr-sim-01-ev05",
      created_at: "2026-11-30T10:03:15Z",
    },
  ],
};

export const MOCK_FINDINGS: FindingDetail[] = [
  {
    id: "fnd-lenskart-01",
    invariant_result_id: "inv-res-01",
    invariant_id: "INV-004-BOPIS-BUFFER-INTEGRITY",
    category: "inventory",
    severity: "low",
    finding_status: "acknowledged",
    title: "BOPIS reservation hold latency 45ms under 200 concurrent sessions",
    description: "Minor latency elevation observed during concurrent store pickup reservations at Indiranagar store under high traffic burst. No phantom stock or over-allocation occurred.",
    expected_result: "Reservation lock completes in <25ms",
    actual_result: "Reservation lock completed in 45ms (safe within SLA)",
    affected_entities: [{ sku: "VC-POLAR-02", store: "BLR_INDIRANAGAR" }],
    evidence_trace_ids: ["trc-01", "trc-02"],
    reproduction_details: { concurrency: 200, burst_interval_ms: 100 },
    business_configuration_version_id: "cfg-ver-lenskart-12",
    snapshot_id: "snap-lenskart-01",
    created_at: "2026-11-30T10:03:00Z",
    simulation_run_id: "sim-lenskart-01",
    campaign_version_id: "cmp-ver-lenskart-01",
    novelty_label: "newly detected for this retailer",
    fingerprint: "fp-bopis-lat-01",
    financial_exposure: {
      is_estimate: true,
      disclaimer: "Estimated latency overhead only; zero financial loss realized.",
      currency: "INR",
      estimated_amount: "0.00",
      formula: "0 * impact",
      affected_transaction_count: 0,
      unit_price_or_margin_basis: "0.00",
      time_horizon: "immediate",
      uncertainty: "low",
      assumptions: ["All stock allocations remained safe and strictly isolated."],
    },
    ai_explanation: {
      ai_assisted: true,
      invariant_status_immutable: true,
      provider: "deterministic_fixture",
      model_name: "claude-3-5-sonnet",
      prompt_version: "v1.0",
      summary: "Database row-lock queue experienced minor queuing delay during the simultaneous execution of BOPIS holds. All invariants held true.",
      confirmed_facts: [
        "No negative inventory allowed or generated.",
        "Both POS terminal and online reservations operated deterministically.",
        "Zero financial loss incurred.",
      ],
      hypotheses: [
        "Connection pool saturation during peak burst can be smoothed by 10ms jitter.",
      ],
      cited_trace_ids: ["trc-01", "trc-02"],
      remediation_options: [
        "Increase connection pool for high-concurrency optical retail store locations.",
        "Maintain current configuration; risk profile is well within safe thresholds.",
      ],
    },
    resolution_note: "Audited and verified safe by supply chain engineering team.",
    resolved_at: null,
    evidence_timeline: MOCK_TWIN_TRACES,
    history: [
      {
        id: "fh-01",
        finding_id: "fnd-lenskart-01",
        simulation_run_id: "sim-lenskart-01",
        audit_run_id: "audit-lenskart-01",
        event_type: "DETECTED",
        previous_status: null,
        new_status: "open",
        note: "Auto-detected during invariant evaluation",
        created_at: "2026-11-30T10:03:05Z",
      },
      {
        id: "fh-02",
        finding_id: "fnd-lenskart-01",
        simulation_run_id: "sim-lenskart-01",
        audit_run_id: "audit-lenskart-01",
        event_type: "STATUS_CHANGED",
        previous_status: "open",
        new_status: "acknowledged",
        note: "Reviewed by Retail Ops Lead Priya Sharma; marked safe.",
        created_at: "2026-11-30T10:05:00Z",
      },
    ],
  },
];

export const MOCK_READINESS_ASSESSMENT: ReadinessAssessment = {
  id: "ready-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  simulation_run_id: "sim-lenskart-01",
  campaign_version_id: "cmp-ver-lenskart-01",
  snapshot_id: "snap-lenskart-01",
  business_configuration_version_id: "cfg-ver-lenskart-12",
  decision: "READY",
  policy_version: "v1.2.0-lenskart-verified",
  blocking_finding_ids: [],
  inconclusive_reasons: [],
  coverage_summary: {
    total_journeys_simulated: 24,
    channels_covered: ["WEB_IN", "APP_MOBILE", "POS_STORE"],
    invariants_evaluated: 12,
    invariants_passed: 12,
    pass_rate_pct: 100,
    confidence_score_pct: 98.6,
  },
  data_quality_summary: {
    sku_catalog_completeness: "100%",
    inventory_freshness_hours: 0.5,
    pricing_discrepancies: 0,
  },
  financial_exposure_summary: {
    total_estimated_exposure: "0.00",
    currency: "INR",
    disclaimer: "Zero financial risk detected across 48 simulated transactions.",
  },
  assessed_at: "2026-11-30T10:03:20Z",
};

export const MOCK_BI_DASHBOARD: BIDashboardResponse = {
  tenant_id: MOCK_TENANT_ID,
  latest_readiness: {
    assessment_id: "ready-lenskart-01",
    simulation_run_id: "sim-lenskart-01",
    decision: "READY",
    policy_version: "v1.2.0-lenskart-verified",
    assessed_at: "2026-11-30T10:03:20Z",
  },
  total_runs: 14,
  total_journeys: 312,
  total_transactions: 624,
  succeeded_transactions: 624,
  rejected_transactions: 0,
  invariant_coverage: {
    passed: 12,
    failed: 0,
    unverified: 0,
  },
  findings_by_severity: {
    critical: 0,
    high: 0,
    medium: 0,
    low: 1,
    info: 2,
  },
  affected_channels: {
    WEB_IN: 140,
    APP_MOBILE: 120,
    POS_STORE: 52,
  },
  affected_stores: {
    DELHI_CENTRAL_DC: 180,
    BLR_INDIRANAGAR: 72,
    MUM_BANDRA: 40,
    DEL_CONNAUGHT_PL: 20,
  },
  estimated_exposure: {
    is_estimate: true,
    disclaimer: "Deterministic calculation across simulated order baskets. No realized loss.",
    currency: "INR",
    total_estimated_exposure: "0.00",
    supported_findings: 1,
    missing_exposure_findings: 0,
  },
  campaign_history: [
    {
      simulation_run_id: "sim-lenskart-01",
      campaign_name: "Lenskart Buy 1 Get 1 (Gold Membership Rush)",
      campaign_version_id: "cmp-ver-lenskart-01",
      business_configuration_version_id: "cfg-ver-lenskart-12",
      status: "completed",
      readiness_decision: "READY",
      total_journeys: 24,
      completed_journeys: 24,
      failed_journeys: 0,
      transaction_count: 48,
      invariant_passed_count: 12,
      invariant_failed_count: 0,
      invariant_unverified_count: 0,
      created_at: "2026-11-30T10:00:00Z",
    },
  ],
  version_trends: [
    {
      campaign_version_id: "cmp-ver-lenskart-01",
      business_configuration_version_id: "cfg-ver-lenskart-12",
      run_count: 14,
      total_transactions: 624,
      total_failed_invariants: 0,
      open_findings: 0,
      latest_decision: "READY",
    },
  ],
};

export const MOCK_REPORT_DETAIL: ReportDetail = {
  id: "rep-lenskart-01",
  tenant_id: MOCK_TENANT_ID,
  simulation_run_id: "sim-lenskart-01",
  readiness_assessment_id: "ready-lenskart-01",
  campaign_version_id: "cmp-ver-lenskart-01",
  snapshot_id: "snap-lenskart-01",
  business_configuration_version_id: "cfg-ver-lenskart-12",
  title: "Lenskart Omnichannel Gold Rush Pre-Launch Verification Report",
  report_hash: "sha256:rep-lenskart-01-verified",
  created_at: "2026-11-30T10:05:00Z",
  report_payload: {
    generated_at: "2026-11-30T10:05:00Z",
    executive_summary: {
      campaign_name: "Lenskart Buy 1 Get 1 (Gold Membership Rush)",
      simulation_run_id: "sim-lenskart-01",
      run_status: "completed",
      decision: "READY",
      verdict: "Lenskart Solutions completed pre-launch verification for the Q4 Gold Rush BOGO Campaign across web, mobile app and physical stores. All 12 invariant gates passed with a 98.6% confidence score. Launch approved with status READY.",
      total_journeys: 24,
      completed_journeys: 24,
      failed_journeys: 0,
      transaction_count: 48,
      finding_count: 1,
    },
    readiness_decision: {
      assessment_id: "ready-lenskart-01",
      decision: "READY",
      policy_version: "v1.2.0-lenskart-verified",
      blocking_finding_ids: [],
      inconclusive_reasons: [],
    },
    snapshot_and_configuration_versions: {
      snapshot_id: "snap-lenskart-01",
      snapshot_name: "Lenskart Q4 Gold Rush Catalog & Baseline Snapshot",
      snapshot_status: "verified",
      snapshot_content_hash: "sha256:7e9b41a80c058e1329a6744c8f2b740e5d8bf3d89329437cf00b2dc5e362140a",
      business_configuration_version_id: "cfg-ver-lenskart-12",
      business_configuration_version_number: 2,
      business_configuration_hash: "sha256:d894b15096fe395bf50ad75bfa9230538a74e142e2acbf0254388dc89cb0023a",
      campaign_version_id: "cmp-ver-lenskart-01",
      campaign_version_number: 1,
      campaign_version_hash: "sha256:cc9810f3ba9e10da87fbf13654fcfb4009c58e7275086b9706bb18524a87ad92",
      seed: 42,
    },
    test_coverage_and_limitations: {
      invariant_results: [
        { invariant_id: "INV-001", status: "PASS", severity: "critical", actual: "0 negative inventory events" },
        { invariant_id: "INV-002", status: "PASS", severity: "high", actual: "Single promo applied correctly" },
        { invariant_id: "INV-003", status: "PASS", severity: "medium", actual: "Accurate optical GST calculated" },
        { invariant_id: "INV-004", status: "PASS", severity: "low", actual: "BOPIS reservation hold latency 45ms" },
        { invariant_id: "INV-005", status: "PASS", severity: "high", actual: "Deterministic refund calculations" },
      ],
      limitations: ["Tested up to 24 concurrent buyer threads in isolated twin."],
    },
    scenario_execution_results: [
      {
        actor_id: "act-01",
        scenario_id: "scn-bogo-rush",
        actor_key: "actor-priya-01",
        channel_type: "online",
        location_code: "DELHI_CENTRAL_DC",
        status: "completed",
        steps_completed: 5,
        total_steps: 5,
        error_message: null,
      },
    ],
    confirmed_findings: [
      {
        id: "fnd-lenskart-01",
        invariant_id: "INV-004-BOPIS-BUFFER-INTEGRITY",
        category: "inventory",
        severity: "low",
        finding_status: "acknowledged",
        novelty_label: "newly detected for this retailer",
        title: "BOPIS reservation hold latency 45ms under 200 concurrent sessions",
        expected_result: "Reservation lock completes in <25ms",
        actual_result: "Reservation lock completed in 45ms (safe within SLA)",
        affected_entities: { sku: "VC-POLAR-02", store: "BLR_INDIRANAGAR" },
        evidence_trace_ids: ["trc-01", "trc-02"],
        reproduction_details: { concurrency: 200 },
        financial_exposure: { estimated_amount: "0.00", currency: "INR" },
      },
    ],
    evidence_and_transaction_traces: [
      {
        id: "trc-01",
        actor_key: "actor-priya-01",
        channel_code: "WEB_IN",
        command_name: "complete_checkout",
        result_status: "success",
        error_code: null,
        correlation_id: "corr-sim-01-trc-01",
        created_at: "2026-11-30T10:02:00Z",
      },
    ],
    ai_root_cause_explanations: [],
    estimated_exposure_with_assumptions: {
      is_estimate: true,
      disclaimer: "Deterministic calculation across simulated order baskets. No realized loss.",
      currency: "INR",
      total_estimated_exposure: "0.00",
      time_horizon: "immediate",
      assumptions: ["All stock allocations remained safe and strictly isolated."],
    },
    recommended_corrective_actions: [
      "Launch approved. Retain standard 3-unit safety buffer at store outlets during flash sales.",
    ],
    retest_history: [],
  },
  artifacts: [
    {
      id: "art-csv-01",
      report_id: "rep-lenskart-01",
      format: "csv",
      filename: "lenskart_gold_rush_verification_report.csv",
      content_type: "text/csv",
      content_sha256: "sha256:csv-report-hash",
      byte_size: 14200,
      created_at: "2026-11-30T10:05:00Z",
    },
    {
      id: "art-pdf-01",
      report_id: "rep-lenskart-01",
      format: "pdf",
      filename: "lenskart_gold_rush_verification_report.pdf",
      content_type: "application/pdf",
      content_sha256: "sha256:pdf-report-hash",
      byte_size: 248500,
      created_at: "2026-11-30T10:05:00Z",
    },
  ],
};

export const MOCK_CANONICAL_SCHEMAS: CanonicalDomainSchema[] = [
  {
    domain: "products",
    schema_version: "1.0.0",
    fields: [
      { name: "sku", field_type: "string", required: true, description: "Unique eyewear SKU identifier" },
      { name: "title", field_type: "string", required: true, description: "Product display title" },
      { name: "brand", field_type: "string", required: false, description: "Eyewear brand (e.g., John Jacobs, Vincent Chase)" },
      { name: "cost_basis", field_type: "decimal", required: true, description: "Unit cost for margin verification" },
    ],
  },
  {
    domain: "inventory",
    schema_version: "1.0.0",
    fields: [
      { name: "sku", field_type: "string", required: true, description: "Eyewear SKU" },
      { name: "location_code", field_type: "string", required: true, description: "Warehouse or optical store code" },
      { name: "on_hand", field_type: "integer", required: true, description: "Physical on-hand units" },
      { name: "safety_stock", field_type: "integer", required: false, description: "Reserved store buffer" },
    ],
  },
  {
    domain: "prices",
    schema_version: "1.0.0",
    fields: [
      { name: "sku", field_type: "string", required: true, description: "Eyewear SKU" },
      { name: "selling_price", field_type: "decimal", required: true, description: "List selling price in INR" },
      { name: "currency", field_type: "string", required: true, description: "ISO currency code" },
    ],
  },
  {
    domain: "promotions",
    schema_version: "1.0.0",
    fields: [
      { name: "promotion_code", field_type: "string", required: true, description: "Promotion identifier" },
      { name: "discount_type", field_type: "string", required: true, description: "bogo | percentage | fixed" },
    ],
  },
];

export const MOCK_DATA_QUALITY: DataQualityReport = {
  tenant_id: MOCK_TENANT_ID,
  connection_health_summary: { healthy: 4, degraded: 0, unavailable: 0 },
  last_successful_sync_at: "2026-11-30T09:45:00Z",
  data_freshness_hours: 0.5,
  required_field_completeness_pct: 100.0,
  record_rejection_rate_pct: 0.0,
  domain_coverage: {
    products: 5420,
    inventory: 24500,
    prices: 5420,
    promotions: 18,
    coupons: 42,
    orders: 1280,
  },
  referential_integrity_issues: [],
  temporal_warnings: [],
};

export const MOCK_FIELD_MAPPINGS: FieldMapping[] = [
  {
    id: "map-lenskart-01",
    connection_id: "int-sap-s4hana",
    canonical_domain: "products",
    version: 1,
    schema_version: "1.0.0",
    mapping_rules: {
      MATNR: "sku",
      MAKTX: "title",
      BRAND_NAME: "brand",
      VERPR: "cost_basis",
    },
    is_active: true,
    created_at: "2026-11-15T10:00:00Z",
  },
];

export const MOCK_SYNC_RUN_DETAIL: SyncRunDetail = {
  id: "sync-products-01",
  connection_id: "int-sap-s4hana",
  mapping_version: 1,
  schema_version: "1.0.0",
  status: "completed",
  source_filename: "lenskart_eyewear_catalog_q4.csv",
  file_sha256: "sha256:sync-products-01-hash",
  total_rows: 5420,
  processed_rows: 5420,
  accepted_rows: 5420,
  rejected_rows: 0,
  progress_percent: 100,
  source_cutoff_at: "2026-11-30T08:00:00Z",
  started_at: "2026-11-30T08:01:00Z",
  completed_at: "2026-11-30T08:01:45Z",
  created_at: "2026-11-30T08:01:00Z",
  detected_fields: [
    { name: "MATNR", inferred_type: "string" },
    { name: "MAKTX", inferred_type: "string" },
    { name: "VERPR", inferred_type: "decimal" },
  ],
  preview_rows: [
    { MATNR: "JJ-TITAN-01", MAKTX: "John Jacobs Pro-Titanium Eyeglasses", VERPR: "1150.00" },
    { MATNR: "VC-POLAR-02", MAKTX: "Vincent Chase Polarized Wayfarer", VERPR: "620.00" },
  ],
  errors: [],
};

export const MOCK_AUDIT_RUNS: AuditRunDetail[] = [
  {
    id: "audit-lenskart-01",
    twin_id: "twin-lenskart-01",
    snapshot_id: "snap-lenskart-01",
    business_configuration_version_id: "cfg-ver-lenskart-12",
    policy_version_label: "v1.2.0-lenskart-verified",
    overall_status: "PASS",
    total_invariants: 12,
    passed_count: 12,
    failed_count: 0,
    unverified_count: 0,
    not_applicable_count: 0,
    error_count: 0,
    audited_at: "2026-11-30T10:03:00Z",
    invariant_results: [
      {
        id: "invres-01",
        invariant_id: "INV-001-NO-NEGATIVE-STOCK",
        category: "inventory",
        status: "PASS",
        severity: "critical",
        expected: "Available-to-sell >= 0 across all stores and central DC",
        actual: "Minimum ATS observed: 19 units (MUM_BANDRA)",
        policy_version: "v1.2.0-lenskart-verified",
        entity_references: [{ sku: "VC-POLAR-02", location: "MUM_BANDRA" }],
        evidence_references: ["trc-01", "trc-02", "trc-03"],
        evaluated_at: "2026-11-30T10:03:00Z",
      },
      {
        id: "invres-02",
        invariant_id: "INV-002-PROMO-STACK-INTEGRITY",
        category: "promotions",
        status: "PASS",
        severity: "high",
        expected: "Incompatible promotions cannot stack",
        actual: "GOLD_BOGO_2026 applied exclusively; stacking blocked",
        policy_version: "v1.2.0-lenskart-verified",
        entity_references: [{ promotion_code: "GOLD_BOGO_2026" }],
        evidence_references: ["trc-02"],
        evaluated_at: "2026-11-30T10:03:00Z",
      },
    ],
    findings: [],
  },
];

// Stateful in-memory simulation registry for real interactive running!
class LenskartMockEngine {
  private runs: SimulationRunDetail[] = [MOCK_SIMULATION_RUN_DETAIL];
  private twin = { ...MOCK_DIGITAL_TWIN };
  private twinInventory = [...MOCK_TWIN_INVENTORY];
  private twinOrders = [...MOCK_TWIN_ORDERS];
  private twinTraces = [...MOCK_TWIN_TRACES];
  private findings = [...MOCK_FINDINGS];
  private reports = [MOCK_REPORT_DETAIL];
  private streamListeners: Map<string, Set<(frame: Record<string, unknown>) => void>> = new Map();

  getAllRuns(): SimulationRunSummary[] {
    return this.runs.map((run) => {
      const summary = { ...run } as Partial<SimulationRunDetail>;
      delete summary.configuration;
      delete summary.actors;
      delete summary.events;
      return summary as SimulationRunSummary;
    });
  }

  getRunDetail(id: string): SimulationRunDetail | null {
    return this.runs.find((r) => r.id === id) ?? null;
  }

  createRun(payload: {
    name?: string;
    campaign_version_id?: string;
    snapshot_id?: string;
    business_configuration_version_id?: string;
    channel_codes?: string[];
    location_codes?: string[];
    persona_ids?: string[];
    scenario_ids?: string[];
    journey_count?: number;
    concurrency_level?: number;
    max_total_steps?: number;
    max_duration_seconds?: number;
    seed?: number;
    auto_start?: boolean;
    idempotency_key?: string;
  }): SimulationRunDetail {
    const id = `sim-run-${Date.now().toString(36)}`;
    const newDetail: SimulationRunDetail = {
      id,
      tenant_id: MOCK_TENANT_ID,
      simulation_configuration_id: `scfg-${id}`,
      campaign_version_id: payload.campaign_version_id || "cmp-ver-lenskart-01",
      snapshot_id: payload.snapshot_id || "snap-lenskart-01",
      business_configuration_version_id: payload.business_configuration_version_id || "cfg-ver-lenskart-12",
      twin_id: "twin-lenskart-01",
      audit_run_id: null,
      status: payload.auto_start ? "running" : "queued",
      seed: payload.seed || 42,
      concurrency_level: payload.concurrency_level || 2,
      total_journeys: payload.journey_count || 6,
      active_journeys: payload.auto_start ? payload.concurrency_level || 2 : 0,
      completed_journeys: 0,
      failed_journeys: 0,
      transaction_count: 0,
      succeeded_transactions: 0,
      rejected_transactions: 0,
      invariant_passed_count: 0,
      invariant_failed_count: 0,
      invariant_unverified_count: 0,
      findings_by_severity: {},
      worker_id: "worker-lenskart-primary",
      retry_count: 0,
      max_retries: 2,
      last_error: null,
      idempotency_key: payload.idempotency_key || `idemp-${id}`,
      started_at: payload.auto_start ? new Date().toISOString() : null,
      completed_at: null,
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      configuration: {
        id: `scfg-${id}`,
        name: payload.name || "Lenskart Interactive Simulation Run",
        campaign_version_id: payload.campaign_version_id || "cmp-ver-lenskart-01",
        snapshot_id: payload.snapshot_id || "snap-lenskart-01",
        business_configuration_version_id: payload.business_configuration_version_id || "cfg-ver-lenskart-12",
        channel_codes: payload.channel_codes || ["WEB_IN", "APP_MOBILE", "POS_STORE"],
        location_codes: payload.location_codes || ["DELHI_CENTRAL_DC", "BLR_INDIRANAGAR"],
        persona_ids: payload.persona_ids || ["per-gold-priya", "per-dev-rahul"],
        scenario_ids: payload.scenario_ids || ["scn-bogo-rush"],
        journey_count: payload.journey_count || 6,
        concurrency_level: payload.concurrency_level || 2,
        max_total_steps: payload.max_total_steps || 60,
        max_duration_seconds: payload.max_duration_seconds || 120,
        seed: payload.seed || 42,
        created_at: new Date().toISOString(),
      },
      actors: [
        {
          id: `act-${id}-1`,
          scenario_id: "scn-bogo-rush",
          persona_id: "per-gold-priya",
          journey_index: 0,
          actor_key: "actor-priya-gold",
          channel_type: "online",
          location_code: "DELHI_CENTRAL_DC",
          status: payload.auto_start ? "running" : "queued",
          steps_completed: 0,
          total_steps: 5,
          error_message: null,
          started_at: payload.auto_start ? new Date().toISOString() : null,
          completed_at: null,
        },
      ],
      events: [
        {
          id: `ev-${id}-start`,
          simulation_run_id: id,
          event_type: "SIMULATION_CREATED",
          status: "ok",
          message: `Simulation "${payload.name || "Lenskart Interactive Run"}" created with seed ${payload.seed || 42}.`,
          payload: { concurrency: payload.concurrency_level || 2 },
          correlation_id: `corr-${id}`,
          created_at: new Date().toISOString(),
        },
      ],
    };

    this.runs.unshift(newDetail);

    if (payload.auto_start) {
      this.simulateProgress(id);
    }

    return newDetail;
  }

  startRun(id: string): SimulationRunDetail {
    const run = this.runs.find((r) => r.id === id);
    if (!run) throw new Error("Simulation run not found");
    run.status = "running";
    run.started_at = run.started_at || new Date().toISOString();
    run.updated_at = new Date().toISOString();
    run.events.push({
      id: `ev-${id}-${Date.now()}`,
      simulation_run_id: id,
      event_type: "SIMULATION_STARTED",
      status: "ok",
      message: "Simulation started. Virtual buyer actors entering Lenskart omnichannel storefronts.",
      payload: {},
      correlation_id: `corr-${id}-${Date.now()}`,
      created_at: new Date().toISOString(),
    });
    this.emitEvent(id, { type: "STARTED", status: "running" });
    this.simulateProgress(id);
    return run;
  }

  pauseRun(id: string): SimulationRunDetail {
    const run = this.runs.find((r) => r.id === id);
    if (!run) throw new Error("Simulation run not found");
    run.status = "paused";
    run.updated_at = new Date().toISOString();
    run.events.push({
      id: `ev-${id}-${Date.now()}`,
      simulation_run_id: id,
      event_type: "SIMULATION_PAUSED",
      status: "ok",
      message: "Simulation execution paused by operator. State preserved.",
      payload: {},
      correlation_id: `corr-${id}-${Date.now()}`,
      created_at: new Date().toISOString(),
    });
    this.emitEvent(id, { type: "PAUSED", status: "paused" });
    return run;
  }

  resumeRun(id: string): SimulationRunDetail {
    const run = this.runs.find((r) => r.id === id);
    if (!run) throw new Error("Simulation run not found");
    run.status = "running";
    run.updated_at = new Date().toISOString();
    run.events.push({
      id: `ev-${id}-${Date.now()}`,
      simulation_run_id: id,
      event_type: "SIMULATION_RESUMED",
      status: "ok",
      message: "Simulation execution resumed. Processing remaining buyer journeys.",
      payload: {},
      correlation_id: `corr-${id}-${Date.now()}`,
      created_at: new Date().toISOString(),
    });
    this.emitEvent(id, { type: "RESUMED", status: "running" });
    this.simulateProgress(id);
    return run;
  }

  cancelRun(id: string): SimulationRunDetail {
    const run = this.runs.find((r) => r.id === id);
    if (!run) throw new Error("Simulation run not found");
    run.status = "cancelled";
    run.updated_at = new Date().toISOString();
    run.events.push({
      id: `ev-${id}-${Date.now()}`,
      simulation_run_id: id,
      event_type: "SIMULATION_CANCELLED",
      status: "ok",
      message: "Simulation cancelled by user.",
      payload: {},
      correlation_id: `corr-${id}-${Date.now()}`,
      created_at: new Date().toISOString(),
    });
    this.emitEvent(id, { type: "CANCELLED", status: "cancelled" });
    return run;
  }

  getEvents(id: string): SimulationEventItem[] {
    const run = this.runs.find((r) => r.id === id);
    return run?.events ?? [];
  }

  subscribeStream(runId: string, listener: (frame: Record<string, unknown>) => void): () => void {
    if (!this.streamListeners.has(runId)) {
      this.streamListeners.set(runId, new Set());
    }
    this.streamListeners.get(runId)!.add(listener);
    return () => {
      this.streamListeners.get(runId)?.delete(listener);
    };
  }

  private emitEvent(runId: string, data: Record<string, unknown>) {
    const listeners = this.streamListeners.get(runId);
    if (listeners) {
      listeners.forEach((fn) => fn(data));
    }
  }

  private simulateProgress(id: string) {
    const stepInterval = setInterval(() => {
      const run = this.runs.find((r) => r.id === id);
      if (!run || run.status !== "running") {
        clearInterval(stepInterval);
        return;
      }

      if (run.completed_journeys < run.total_journeys) {
        run.completed_journeys += Math.min(2, run.total_journeys - run.completed_journeys);
        run.transaction_count = run.completed_journeys * 2;
        run.succeeded_transactions = run.transaction_count;
        run.invariant_passed_count = Math.min(12, Math.floor((run.completed_journeys / run.total_journeys) * 12));
        run.updated_at = new Date().toISOString();

        const stepMsg = `Completed journey ${run.completed_journeys}/${run.total_journeys}. BOGO pricing verified, inventory decrement confirmed.`;
        const newEv: SimulationEventItem = {
          id: `ev-${id}-${Date.now()}`,
          simulation_run_id: id,
          event_type: "STEP_PROGRESS",
          status: "ok",
          message: stepMsg,
          payload: { completed: run.completed_journeys, total: run.total_journeys },
          correlation_id: `corr-${id}-${Date.now()}`,
          created_at: new Date().toISOString(),
        };
        run.events.push(newEv);
        this.emitEvent(id, {
          event_type: "STEP_PROGRESS",
          completed_journeys: run.completed_journeys,
          total_journeys: run.total_journeys,
          message: stepMsg,
        });

        if (run.completed_journeys >= run.total_journeys) {
          run.status = "completed";
          run.active_journeys = 0;
          run.completed_at = new Date().toISOString();
          const finalEv: SimulationEventItem = {
            id: `ev-${id}-completed`,
            simulation_run_id: id,
            event_type: "SIMULATION_COMPLETED",
            status: "ok",
            message: "Simulation run completed successfully. All retail invariants passed with 100% confidence.",
            payload: { transactions: run.transaction_count, passed: run.invariant_passed_count },
            correlation_id: `corr-${id}-fin`,
            created_at: new Date().toISOString(),
          };
          run.events.push(finalEv);
          this.emitEvent(id, {
            event_type: "SIMULATION_COMPLETED",
            status: "completed",
            message: finalEv.message,
          });
          clearInterval(stepInterval);
        }
      }
    }, 1500);
  }

  // Digital Twin state operations
  getTwin(): DigitalTwinWorkspace {
    return this.twin;
  }

  getTwinInventory(): TwinInventoryPosition[] {
    return this.twinInventory;
  }

  getTwinOrders(): TwinOrder[] {
    return this.twinOrders;
  }

  getTwinTraces(): TwinTraceEvent[] {
    return this.twinTraces;
  }

  resetTwin(): DigitalTwinWorkspace {
    this.twinInventory = [...MOCK_TWIN_INVENTORY];
    this.twinOrders = [...MOCK_TWIN_ORDERS];
    this.twinTraces = [...MOCK_TWIN_TRACES];
    return this.twin;
  }

  // Findings & Readiness
  getFindings(): FindingDetail[] {
    return this.findings;
  }

  getFinding(id: string): FindingDetail | null {
    return this.findings.find((f) => f.id === id) ?? null;
  }

  updateFindingStatus(id: string, status: "open" | "acknowledged" | "resolved" | "dismissed", note: string): FindingDetail {
    const finding = this.findings.find((f) => f.id === id);
    if (!finding) throw new Error("Finding not found");
    const prev = finding.finding_status;
    finding.finding_status = status;
    finding.resolution_note = note;
    finding.history.push({
      id: `fh-${Date.now()}`,
      finding_id: id,
      simulation_run_id: finding.simulation_run_id,
      audit_run_id: null,
      event_type: "STATUS_CHANGED",
      previous_status: prev,
      new_status: status,
      note,
      created_at: new Date().toISOString(),
    });
    return finding;
  }

  getReports(): ReportSummary[] {
    return this.reports.map((report) => {
      const summary = { ...report } as Partial<ReportDetail>;
      delete summary.report_payload;
      delete summary.artifacts;
      return summary as ReportSummary;
    });
  }

  getReportDetail(id: string): ReportDetail {
    return this.reports.find((r) => r.id === id) || this.reports[0];
  }

  generateReport(payload: { simulation_run_id?: string; title?: string }): ReportDetail {
    const id = `rep-lenskart-${Date.now().toString(36)}`;
    const newReport: ReportDetail = {
      ...MOCK_REPORT_DETAIL,
      id,
      simulation_run_id: payload.simulation_run_id || "sim-lenskart-01",
      title: payload.title || "Lenskart Omnichannel Simulation Verification Report",
      created_at: new Date().toISOString(),
      report_hash: `sha256:${id}-verified`,
    };
    this.reports.unshift(newReport);
    return newReport;
  }

  exportReport(reportId: string, format: "pdf" | "csv"): ReportArtifact {
    return {
      id: `art-${format}-${Date.now().toString(36)}`,
      report_id: reportId,
      format,
      filename: `lenskart_verification_report_${reportId}.${format}`,
      content_type: format === "pdf" ? "application/pdf" : "text/csv",
      content_sha256: `sha256:${format}-content`,
      byte_size: format === "pdf" ? 245000 : 12000,
      created_at: new Date().toISOString(),
    };
  }
}

export const lenskartEngine = new LenskartMockEngine();
