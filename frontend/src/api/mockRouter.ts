import {
  MOCK_AUDIT_RUNS,
  MOCK_BI_DASHBOARD,
  MOCK_BUSINESS_PROFILE,
  MOCK_CAMPAIGN,
  MOCK_CANONICAL_SCHEMAS,
  MOCK_CHANNELS,
  MOCK_CONFIG,
  MOCK_DATA_QUALITY,
  MOCK_FIELD_MAPPINGS,
  MOCK_HEALTH,
  MOCK_INTEGRATIONS,
  MOCK_LENSKART_TENANT,
  MOCK_LENSKART_USER,
  MOCK_LOCATIONS,
  MOCK_ME_RESPONSE,
  MOCK_ONBOARDING_STATUS,
  MOCK_PERSONA_CATEGORIES,
  MOCK_PERSONAS,
  MOCK_READINESS,
  MOCK_READINESS_ASSESSMENT,
  MOCK_ROLES,
  MOCK_SCENARIO_TEMPLATES,
  MOCK_SCENARIOS,
  MOCK_SNAPSHOT,
  MOCK_SYNC_RUN_DETAIL,
  MOCK_TEAM_MEMBERS,
  MOCK_TENANT_ID,
  lenskartEngine,
} from "@/api/mockLenskartData";

import type {
  PersonaPayload,
  PersonaRecord,
  ScenarioPayload,
  ScenarioRecord,
} from "@/types/api";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type MockBody = Record<string, any>;

function parseJsonBody(body: BodyInit | null | undefined): MockBody {
  if (typeof body !== "string" || !body.trim()) {
    return {};
  }
  try {
    return JSON.parse(body) as MockBody;
  } catch {
    return {};
  }
}

export async function routeMockRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const cleanPath = path.split("?")[0].replace(/\/$/, "");
  const body = parseJsonBody(init?.body);

  // System Health & Readiness
  if (cleanPath === "/health") {
    return MOCK_HEALTH as unknown as T;
  }
  if (cleanPath === "/health/ready") {
    return MOCK_READINESS as unknown as T;
  }

  // Identity & Tenancy
  if (cleanPath === "/auth/me") {
    return MOCK_ME_RESPONSE as unknown as T;
  }
  if (cleanPath === "/auth/login" || cleanPath === "/auth/register" || cleanPath === "/tenants/switch") {
    return {
      access_token: "mock-lenskart-access-token",
      token_type: "bearer",
      expires_at: new Date(Date.now() + 86400000).toISOString(),
      user: MOCK_LENSKART_USER,
      active_tenant: MOCK_LENSKART_TENANT,
      permissions: MOCK_ME_RESPONSE.permissions,
    } as unknown as T;
  }
  if (cleanPath === "/auth/logout") {
    return { status: "logged_out" } as unknown as T;
  }
  if (cleanPath === "/tenants") {
    return MOCK_LENSKART_TENANT as unknown as T;
  }

  // Team & Roles
  if (cleanPath === "/roles" || cleanPath === "/tenants/current/roles") {
    return MOCK_ROLES as unknown as T;
  }
  if (cleanPath === "/team/members" || cleanPath === "/tenants/current/members") {
    if (method === "POST") {
      const newMember = {
        membership_id: `m-${Date.now()}`,
        user_id: `usr-${Date.now()}`,
        email: body.email || "member@lenskart.com",
        full_name: body.full_name || "New Team Member",
        role_name: body.role_name || "retail_operator",
        status: "active" as const,
        created_at: new Date().toISOString(),
      };
      MOCK_TEAM_MEMBERS.push(newMember);
      return newMember as unknown as T;
    }
    return MOCK_TEAM_MEMBERS as unknown as T;
  }
  if (cleanPath.startsWith("/team/members/")) {
    const membershipId = cleanPath.split("/")[3];
    const idx = MOCK_TEAM_MEMBERS.findIndex((m) => m.membership_id === membershipId);
    if (method === "DELETE") {
      if (idx >= 0) MOCK_TEAM_MEMBERS.splice(idx, 1);
      return undefined as unknown as T;
    }
    if (method === "PATCH" && idx >= 0) {
      Object.assign(MOCK_TEAM_MEMBERS[idx], body);
      return MOCK_TEAM_MEMBERS[idx] as unknown as T;
    }
    return (MOCK_TEAM_MEMBERS[idx] ?? MOCK_TEAM_MEMBERS[0]) as unknown as T;
  }

  // Business Profile & Onboarding
  if (cleanPath === "/business-profile") {
    if (method === "PUT") {
      Object.assign(MOCK_BUSINESS_PROFILE, body, { updated_at: new Date().toISOString() });
      return MOCK_BUSINESS_PROFILE as unknown as T;
    }
    return MOCK_BUSINESS_PROFILE as unknown as T;
  }
  if (cleanPath === "/onboarding/status") {
    return MOCK_ONBOARDING_STATUS as unknown as T;
  }
  if (cleanPath === "/onboarding/complete") {
    MOCK_ONBOARDING_STATUS.is_complete = true;
    MOCK_ONBOARDING_STATUS.onboarding_status = "completed";
    return MOCK_ONBOARDING_STATUS as unknown as T;
  }
  if (cleanPath === "/locations") {
    if (method === "POST") {
      const newLoc = {
        id: `loc-${Date.now()}`,
        tenant_id: MOCK_TENANT_ID,
        code: body.code,
        name: body.name,
        location_type: body.location_type,
        country: body.country || "IN",
        timezone: body.timezone || "Asia/Kolkata",
        address_line1: body.address_line1 || null,
        city: body.city || null,
        is_active: true,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      MOCK_LOCATIONS.push(newLoc);
      return newLoc as unknown as T;
    }
    return MOCK_LOCATIONS as unknown as T;
  }
  if (cleanPath === "/channels") {
    if (method === "POST") {
      const newChan = {
        id: `chn-${Date.now()}`,
        tenant_id: MOCK_TENANT_ID,
        code: body.code,
        name: body.name,
        channel_type: body.channel_type,
        currency: body.currency || "INR",
        is_active: true,
        linked_location_ids: [],
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      MOCK_CHANNELS.push(newChan);
      return newChan as unknown as T;
    }
    return MOCK_CHANNELS as unknown as T;
  }
  if (cleanPath.startsWith("/channels/") && (cleanPath.endsWith("/locations") || cleanPath.includes("/link-location/"))) {
    return undefined as unknown as T;
  }

  // Integrations, Canonical Data & Snapshots
  if (cleanPath === "/integrations") {
    if (method === "POST") {
      const created = {
        id: `int-${Date.now()}`,
        tenant_id: MOCK_TENANT_ID,
        name: body.name || "Custom Connector",
        source_type: body.source_type || "csv_file",
        canonical_domain: body.canonical_domain || "products",
        status: "active",
        connection_health: "healthy",
        last_tested_at: new Date().toISOString(),
        last_successful_sync_at: new Date().toISOString(),
        config_metadata: {},
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      MOCK_INTEGRATIONS.push(created);
      return created as unknown as T;
    }
    return MOCK_INTEGRATIONS as unknown as T;
  }
  if (cleanPath.startsWith("/integrations/sync-runs/")) {
    return MOCK_SYNC_RUN_DETAIL as unknown as T;
  }
  if (cleanPath.startsWith("/integrations/")) {
    const parts = cleanPath.split("/");
    const connId = parts[2];
    const sub = parts[3];

    if (sub === "test") {
      return {
        connection_id: connId,
        ok: true,
        connection_health: "healthy",
        message: "Connection verified against Lenskart staging adapter.",
        checked_at: new Date().toISOString(),
      } as unknown as T;
    }
    if (sub === "upload") {
      return {
        sync_run_id: MOCK_SYNC_RUN_DETAIL.id,
        connection_id: connId,
        source_filename: "lenskart_upload.csv",
        file_sha256: "sha256:upload-preview",
        total_rows: 120,
        detected_fields: [
          { name: "MATNR", inferred_type: "string", sample_values: ["JJ-TITAN-01", "VC-POLAR-02"] },
          { name: "MAKTX", inferred_type: "string", sample_values: ["John Jacobs Titanium", "Vincent Chase Polarized"] },
        ],
        preview_rows: MOCK_SYNC_RUN_DETAIL.preview_rows,
        suggested_mapping: { MATNR: "sku", MAKTX: "title" },
      } as unknown as T;
    }
    if (sub === "mappings") {
      if (method === "PUT") {
        return { ...MOCK_FIELD_MAPPINGS[0], connection_id: connId, mapping_rules: body.mapping_rules || {} } as unknown as T;
      }
      return MOCK_FIELD_MAPPINGS as unknown as T;
    }
    if (sub === "imports") {
      return MOCK_SYNC_RUN_DETAIL as unknown as T;
    }
    if (sub === "sync-runs") {
      return [MOCK_SYNC_RUN_DETAIL] as unknown as T;
    }
    if (sub === "sync") {
      return { sync_id: `sync-${Date.now()}`, status: "completed" } as unknown as T;
    }
  }
  if (cleanPath === "/canonical/schemas") {
    return MOCK_CANONICAL_SCHEMAS as unknown as T;
  }
  if (cleanPath === "/canonical/data-quality") {
    return MOCK_DATA_QUALITY as unknown as T;
  }
  if (cleanPath === "/snapshots" || cleanPath === "/canonical/snapshots") {
    if (method === "POST") {
      return { ...MOCK_SNAPSHOT, name: body.name || MOCK_SNAPSHOT.name } as unknown as T;
    }
    return [MOCK_SNAPSHOT] as unknown as T;
  }

  // Business Configurations & Campaigns
  if (cleanPath === "/business-configurations" || cleanPath === "/configurations") {
    if (method === "POST") {
      return MOCK_CONFIG as unknown as T;
    }
    return [MOCK_CONFIG] as unknown as T;
  }
  if (cleanPath.startsWith("/business-configurations/") || cleanPath.startsWith("/configurations/")) {
    if (cleanPath.includes("/compare")) {
      return {
        configuration_id: MOCK_CONFIG.id,
        from_version: 1,
        to_version: 2,
        from_content_hash: "sha256:v1",
        to_content_hash: MOCK_CONFIG.versions[0].content_hash,
        difference_count: 0,
        differences: [],
      } as unknown as T;
    }
    if (cleanPath.endsWith("/versions") || cleanPath.endsWith("/publish") || method === "PUT") {
      return MOCK_CONFIG.versions[0] as unknown as T;
    }
    return MOCK_CONFIG as unknown as T;
  }
  if (cleanPath === "/campaigns") {
    if (method === "POST") {
      return MOCK_CAMPAIGN as unknown as T;
    }
    return [MOCK_CAMPAIGN] as unknown as T;
  }
  if (cleanPath.startsWith("/campaigns/")) {
    if (cleanPath.endsWith("/publish")) {
      return MOCK_CAMPAIGN.versions[0] as unknown as T;
    }
    return MOCK_CAMPAIGN as unknown as T;
  }

  // Personas
  if (cleanPath === "/personas/categories") {
    return MOCK_PERSONA_CATEGORIES as unknown as T;
  }
  if (cleanPath === "/personas/generate") {
    return {
      provider: "deterministic",
      model_name: "claude-3-5-sonnet",
      prompt_version: "v1.0",
      generation_seed: 42,
      saved_to_library: true,
      generated_personas: MOCK_PERSONAS.map((p) => p.active_version!.persona_payload),
      saved_records: MOCK_PERSONAS,
    } as unknown as T;
  }
  if (cleanPath === "/personas") {
    if (method === "POST") {
      const payload = (body.persona || body) as PersonaPayload;
      const newRec: PersonaRecord = {
        id: `per-${Date.now()}`,
        tenant_id: MOCK_TENANT_ID,
        name: payload.name || "Custom Eyewear Shopper",
        category: payload.category || "promotion_sensitive",
        source_type: "user_created",
        is_selected: Boolean(body.is_selected ?? true),
        active_version_id: `pver-${Date.now()}`,
        active_version: {
          id: `pver-${Date.now()}`,
          persona_id: `per-${Date.now()}`,
          version_number: 1,
          status: "active",
          persona_payload: payload,
          provider: "user",
          model_name: null,
          prompt_version: null,
          generation_seed: null,
          content_hash: "sha256:custom",
          created_at: new Date().toISOString(),
        },
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      MOCK_PERSONAS.push(newRec);
      return newRec as unknown as T;
    }
    return MOCK_PERSONAS as unknown as T;
  }
  if (cleanPath.startsWith("/personas/")) {
    const id = cleanPath.split("/")[2];
    const item = MOCK_PERSONAS.find((p) => p.id === id) || MOCK_PERSONAS[0];
    if (cleanPath.endsWith("/selection") && method === "PATCH") {
      item.is_selected = Boolean(body.is_selected);
    }
    return item as unknown as T;
  }

  // Scenarios
  if (cleanPath === "/scenarios/templates") {
    return MOCK_SCENARIO_TEMPLATES as unknown as T;
  }
  if (cleanPath === "/scenarios/generate") {
    return {
      provider: "deterministic",
      model_name: "claude-3-5-sonnet",
      prompt_version: "v1.0",
      generation_seed: 101,
      saved_to_library: true,
      generated_scenarios: MOCK_SCENARIOS.map((s) => s.active_version!.scenario_payload),
      validation_reports: MOCK_SCENARIOS.map((s) => s.active_version!.validation_report),
      saved_records: MOCK_SCENARIOS,
    } as unknown as T;
  }
  if (cleanPath === "/scenarios/validate") {
    return {
      passed: true,
      gates: [
        { gate: "Schema Conformance", passed: true, messages: ["Structure is valid"] },
        { gate: "Command Allowlist", passed: true, messages: ["Commands are registered"] },
        { gate: "Domain Coverage", passed: true, messages: ["Domains exist"] },
        { gate: "Precondition Graph", passed: true, messages: ["Preconditions satisfied"] },
        { gate: "Tenant Boundary", passed: true, messages: ["Boundary intact"] },
        { gate: "Invariant Alignment", passed: true, messages: ["Invariants targeted"] },
      ],
      checked_config_version_id: "cfg-ver-lenskart-12",
      checked_snapshot_id: "snap-lenskart-01",
    } as unknown as T;
  }
  if (cleanPath === "/scenarios") {
    if (method === "POST") {
      const payload = (body.scenario || body) as ScenarioPayload;
      const newScn: ScenarioRecord = {
        id: `scn-${Date.now()}`,
        tenant_id: MOCK_TENANT_ID,
        name: payload.name || "Custom Omnichannel Scenario",
        category: payload.category || "promotion_discount_stacking",
        source_type: String(body.source_type || "user_created"),
        is_enabled: Boolean(body.is_enabled ?? true),
        active_version_id: `sver-${Date.now()}`,
        active_version: {
          id: `sver-${Date.now()}`,
          scenario_id: `scn-${Date.now()}`,
          version_number: 1,
          status: "active",
          scenario_payload: payload,
          validation_report: {
            passed: true,
            gates: [{ gate: "Schema Conformance", passed: true, messages: ["Valid"] }],
            checked_config_version_id: "cfg-ver-lenskart-12",
            checked_snapshot_id: "snap-lenskart-01",
          },
          business_configuration_version_id: "cfg-ver-lenskart-12",
          snapshot_id: "snap-lenskart-01",
          provider: "user",
          model_name: null,
          prompt_version: null,
          generation_seed: null,
          content_hash: "sha256:custom-scn",
          created_at: new Date().toISOString(),
        },
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
      };
      MOCK_SCENARIOS.push(newScn);
      return newScn as unknown as T;
    }
    return MOCK_SCENARIOS as unknown as T;
  }
  if (cleanPath.startsWith("/scenarios/")) {
    const id = cleanPath.split("/")[2];
    const scn = MOCK_SCENARIOS.find((s) => s.id === id) || MOCK_SCENARIOS[0];
    if (cleanPath.endsWith("/validate")) {
      return scn.active_version as unknown as T;
    }
    if (cleanPath.endsWith("/enabled") && method === "PATCH") {
      scn.is_enabled = Boolean(body.is_enabled);
    }
    return scn as unknown as T;
  }

  // Digital Twin
  if (cleanPath === "/digital-twins") {
    if (method === "POST") {
      return lenskartEngine.getTwin() as unknown as T;
    }
    return [lenskartEngine.getTwin()] as unknown as T;
  }
  if (cleanPath.startsWith("/digital-twins/")) {
    if (cleanPath.endsWith("/reset")) {
      return lenskartEngine.resetTwin() as unknown as T;
    }
    if (cleanPath.endsWith("/inventory")) {
      return lenskartEngine.getTwinInventory() as unknown as T;
    }
    if (cleanPath.endsWith("/orders")) {
      return lenskartEngine.getTwinOrders() as unknown as T;
    }
    if (cleanPath.endsWith("/traces") || cleanPath.endsWith("/events")) {
      return lenskartEngine.getTwinTraces() as unknown as T;
    }
    if (cleanPath.endsWith("/commands")) {
      return {
        trace_id: `trc-cmd-${Date.now()}`,
        command_name: body.command_name || "test_command",
        actor_key: body.actor_key || "actor-test",
        channel_code: body.channel_type === "pos" ? "POS_STORE" : "WEB_IN",
        location_code: body.location_code || "DELHI_CENTRAL_DC",
        result_status: "success",
        error_code: null,
        error_message: null,
        state_before: {},
        state_after: {},
        entity_refs: {},
        data: { message: "Command executed cleanly against Lenskart digital twin" },
      } as unknown as T;
    }
    if (cleanPath.endsWith("/execute-scenario")) {
      return {
        run_id: `sim-exec-${Date.now()}`,
        twin_id: "twin-lenskart-01",
        scenario_name: "Lenskart Scenario Execution",
        concurrent_mode: true,
        total_commands: 5,
        succeeded_commands: 5,
        rejected_commands: 0,
        replayed_commands: 0,
        final_state_hash: "sha256:final-state-ok",
        actor_summaries: [],
      } as unknown as T;
    }
    if (cleanPath.endsWith("/audit")) {
      return MOCK_AUDIT_RUNS[0] as unknown as T;
    }
    if (cleanPath.endsWith("/audits")) {
      return MOCK_AUDIT_RUNS as unknown as T;
    }
    if (cleanPath.includes("/audits/")) {
      return MOCK_AUDIT_RUNS[0] as unknown as T;
    }
  }

  // Simulations
  if (cleanPath === "/simulations") {
    if (method === "POST") {
      return lenskartEngine.createRun(body) as unknown as T;
    }
    return lenskartEngine.getAllRuns() as unknown as T;
  }
  if (cleanPath.startsWith("/simulations/")) {
    const parts = cleanPath.split("/");
    const runId = parts[2];
    const subAction = parts[3];

    if (!subAction) {
      const detail = lenskartEngine.getRunDetail(runId);
      return (detail || lenskartEngine.getAllRuns()[0]) as unknown as T;
    }
    if (subAction === "start") {
      return lenskartEngine.startRun(runId) as unknown as T;
    }
    if (subAction === "pause") {
      return lenskartEngine.pauseRun(runId) as unknown as T;
    }
    if (subAction === "resume") {
      return lenskartEngine.resumeRun(runId) as unknown as T;
    }
    if (subAction === "cancel") {
      return lenskartEngine.cancelRun(runId) as unknown as T;
    }
    if (subAction === "events") {
      return lenskartEngine.getEvents(runId) as unknown as T;
    }
  }

  // Findings & Readiness
  if (cleanPath === "/findings") {
    return lenskartEngine.getFindings() as unknown as T;
  }
  if (cleanPath.startsWith("/findings/")) {
    const parts = cleanPath.split("/");
    const findingId = parts[2];
    const subAction = parts[3];

    if (subAction === "status") {
      return lenskartEngine.updateFindingStatus(findingId, body.status, body.note) as unknown as T;
    }
    if (subAction === "explain") {
      const finding = lenskartEngine.getFinding(findingId) || lenskartEngine.getFindings()[0];
      return finding as unknown as T;
    }
    if (subAction === "retest") {
      return {
        finding_id: findingId,
        retest_status: "PASSED",
        passed: true,
        finding_status: "resolved",
      } as unknown as T;
    }
    const finding = lenskartEngine.getFinding(findingId) || lenskartEngine.getFindings()[0];
    return finding as unknown as T;
  }
  if (cleanPath === "/readiness") {
    return [MOCK_READINESS_ASSESSMENT] as unknown as T;
  }
  if (cleanPath === "/readiness/evaluate" || cleanPath.startsWith("/readiness/evaluate/")) {
    return MOCK_READINESS_ASSESSMENT as unknown as T;
  }

  // Reports & BI Dashboard
  if (cleanPath === "/reports/dashboard") {
    return MOCK_BI_DASHBOARD as unknown as T;
  }
  if (cleanPath === "/reports") {
    if (method === "POST") {
      return lenskartEngine.generateReport(body) as unknown as T;
    }
    return lenskartEngine.getReports() as unknown as T;
  }
  if (cleanPath.startsWith("/reports/")) {
    const parts = cleanPath.split("/");
    const reportId = parts[2];
    const subAction = parts[3];

    if (subAction === "exports") {
      return lenskartEngine.exportReport(reportId, body.format || "pdf") as unknown as T;
    }
    return lenskartEngine.getReportDetail(reportId) as unknown as T;
  }

  return {} as unknown as T;
}
