import { apiRequest } from "@/api/client";
import type { FindingDetail, ReadinessAssessment } from "@/types/api";

export async function fetchFindings(params?: {
  severity?: string;
  status?: string;
  sku?: string;
}): Promise<FindingDetail[]> {
  const search = new URLSearchParams();
  if (params?.severity) search.set("severity", params.severity);
  if (params?.status) search.set("status", params.status);
  if (params?.sku) search.set("sku", params.sku);
  const qs = search.toString();
  return apiRequest<FindingDetail[]>(`/findings${qs ? `?${qs}` : ""}`);
}

export async function fetchFindingDetail(findingId: string): Promise<FindingDetail> {
  return apiRequest<FindingDetail>(`/findings/${findingId}`);
}

export async function updateFindingStatus(
  findingId: string,
  payload: { status: "open" | "acknowledged" | "resolved" | "dismissed"; note: string }
): Promise<FindingDetail> {
  return apiRequest<FindingDetail>(`/findings/${findingId}/status`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function explainFinding(
  findingId: string,
  mode: "deterministic_fixture" | "ai_claude" = "deterministic_fixture"
): Promise<FindingDetail> {
  return apiRequest<FindingDetail>(`/findings/${findingId}/explain`, {
    method: "POST",
    body: JSON.stringify({ mode }),
  });
}

export async function retestFinding(
  findingId: string,
  payload: { business_configuration_version_id?: string | null; resolve_on_pass?: boolean }
): Promise<{
  finding_id: string;
  retest_status: string;
  passed: boolean;
  finding_status: string;
}> {
  return apiRequest(`/findings/${findingId}/retest`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchReadinessAssessments(): Promise<ReadinessAssessment[]> {
  return apiRequest<ReadinessAssessment[]>("/readiness");
}

export async function evaluateReadiness(simulationRunId: string): Promise<ReadinessAssessment> {
  return apiRequest<ReadinessAssessment>("/readiness/evaluate", {
    method: "POST",
    body: JSON.stringify({ simulation_run_id: simulationRunId }),
  });
}
