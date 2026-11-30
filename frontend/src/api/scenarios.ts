import { apiRequest } from "@/api/client";
import type {
  ScenarioCategory,
  ScenarioGenerateResponse,
  ScenarioPayload,
  ScenarioRecord,
  ScenarioTemplate,
  ScenarioVersion,
} from "@/types/api";

export async function fetchScenarioTemplates(): Promise<ScenarioTemplate[]> {
  return apiRequest<ScenarioTemplate[]>("/scenarios/templates");
}

export async function fetchScenarios(params?: {
  category?: string;
  enabledOnly?: boolean;
}): Promise<ScenarioRecord[]> {
  const search = new URLSearchParams();
  if (params?.category) {
    search.set("category", params.category);
  }
  if (params?.enabledOnly) {
    search.set("enabled_only", "true");
  }
  const qs = search.toString();
  return apiRequest<ScenarioRecord[]>(`/scenarios${qs ? `?${qs}` : ""}`);
}

export async function generateScenarios(payload: {
  categories: ScenarioCategory[];
  count: number;
  mode: "deterministic_fixture" | "ai_claude";
  seed?: number | null;
  retailer_context?: string;
  snapshot_id?: string | null;
  save_to_library: boolean;
}): Promise<ScenarioGenerateResponse> {
  return apiRequest<ScenarioGenerateResponse>("/scenarios/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createScenarioFromTemplate(
  scenario: ScenarioPayload,
  snapshotId?: string | null
): Promise<ScenarioRecord> {
  return apiRequest<ScenarioRecord>("/scenarios", {
    method: "POST",
    body: JSON.stringify({
      scenario,
      source_type: "template",
      snapshot_id: snapshotId || null,
      is_enabled: true,
    }),
  });
}

export async function updateScenario(
  scenarioId: string,
  scenario: ScenarioPayload
): Promise<ScenarioRecord> {
  return apiRequest<ScenarioRecord>(`/scenarios/${scenarioId}`, {
    method: "PUT",
    body: JSON.stringify({ scenario }),
  });
}

export async function validateScenario(
  scenarioId: string,
  params: {
    businessConfigurationVersionId?: string | null;
    snapshotId?: string | null;
    requireSnapshotData?: boolean;
  }
): Promise<ScenarioVersion> {
  return apiRequest<ScenarioVersion>(`/scenarios/${scenarioId}/validate`, {
    method: "POST",
    body: JSON.stringify({
      business_configuration_version_id: params.businessConfigurationVersionId || null,
      snapshot_id: params.snapshotId || null,
      require_snapshot_data: Boolean(params.requireSnapshotData),
    }),
  });
}

export async function toggleScenarioEnabled(
  scenarioId: string,
  isEnabled: boolean
): Promise<ScenarioRecord> {
  return apiRequest<ScenarioRecord>(`/scenarios/${scenarioId}/enabled`, {
    method: "PATCH",
    body: JSON.stringify({ is_enabled: isEnabled }),
  });
}
