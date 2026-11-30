import { apiRequest } from "@/api/client";
import type {
  CanonicalDomain,
  CanonicalDomainSchema,
  ConnectionTestResult,
  DataQualityReport,
  DigitalTwinSnapshot,
  FieldMapping,
  IntegrationConnection,
  SourceType,
  SyncRun,
  SyncRunDetail,
  UploadPreview,
} from "@/types/api";

export async function fetchIntegrations(): Promise<IntegrationConnection[]> {
  return apiRequest<IntegrationConnection[]>("/integrations");
}

export async function createIntegration(payload: {
  name: string;
  source_type: SourceType;
  canonical_domain: CanonicalDomain;
}): Promise<IntegrationConnection> {
  return apiRequest<IntegrationConnection>("/integrations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function testIntegration(connectionId: string): Promise<ConnectionTestResult> {
  return apiRequest<ConnectionTestResult>(`/integrations/${connectionId}/test`, {
    method: "POST",
  });
}

export async function uploadIntegrationFile(
  connectionId: string,
  file: File
): Promise<UploadPreview> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest<UploadPreview>(`/integrations/${connectionId}/upload`, {
    method: "POST",
    body: form,
  });
}

export async function fetchMappings(connectionId: string): Promise<FieldMapping[]> {
  return apiRequest<FieldMapping[]>(`/integrations/${connectionId}/mappings`);
}

export async function saveMapping(
  connectionId: string,
  mappingRules: Record<string, string>
): Promise<FieldMapping> {
  return apiRequest<FieldMapping>(`/integrations/${connectionId}/mappings`, {
    method: "PUT",
    body: JSON.stringify({ mapping_rules: mappingRules }),
  });
}

export async function executeImport(
  connectionId: string,
  syncRunId: string
): Promise<SyncRunDetail> {
  return apiRequest<SyncRunDetail>(`/integrations/${connectionId}/imports`, {
    method: "POST",
    body: JSON.stringify({ sync_run_id: syncRunId }),
  });
}

export async function fetchSyncRuns(connectionId: string): Promise<SyncRun[]> {
  return apiRequest<SyncRun[]>(`/integrations/${connectionId}/sync-runs`);
}

export async function fetchSyncRunDetail(syncRunId: string): Promise<SyncRunDetail> {
  return apiRequest<SyncRunDetail>(`/integrations/sync-runs/${syncRunId}`);
}

export async function fetchCanonicalSchemas(): Promise<CanonicalDomainSchema[]> {
  return apiRequest<CanonicalDomainSchema[]>("/canonical/schemas");
}

export async function fetchDataQuality(): Promise<DataQualityReport> {
  return apiRequest<DataQualityReport>("/canonical/data-quality");
}

export async function fetchSnapshots(): Promise<DigitalTwinSnapshot[]> {
  return apiRequest<DigitalTwinSnapshot[]>("/snapshots");
}

export async function createSnapshot(name: string): Promise<DigitalTwinSnapshot> {
  return apiRequest<DigitalTwinSnapshot>("/snapshots", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}
