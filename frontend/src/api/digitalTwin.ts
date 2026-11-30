import { apiRequest } from "@/api/client";
import type {
  AuditRunDetail,
  CommandExecutionResult,
  DigitalTwinWorkspace,
  ExecuteScenarioResponse,
  TwinInventoryPosition,
  TwinOrder,
  TwinTraceEvent,
} from "@/types/api";

export async function fetchDigitalTwins(): Promise<DigitalTwinWorkspace[]> {
  return apiRequest<DigitalTwinWorkspace[]>("/digital-twins");
}

export async function createDigitalTwin(payload: {
  name: string;
  snapshot_id: string;
  business_configuration_version_id: string;
  seed?: number;
}): Promise<DigitalTwinWorkspace> {
  return apiRequest<DigitalTwinWorkspace>("/digital-twins", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function resetDigitalTwin(twinId: string): Promise<DigitalTwinWorkspace> {
  return apiRequest<DigitalTwinWorkspace>(`/digital-twins/${twinId}/reset`, {
    method: "POST",
  });
}

export async function executeTwinCommand(
  twinId: string,
  payload: {
    command_name: string;
    actor_key: string;
    channel_type: "online" | "pos" | "marketplace";
    location_code?: string | null;
    parameters: Record<string, unknown>;
    idempotency_key?: string | null;
  }
): Promise<CommandExecutionResult> {
  return apiRequest<CommandExecutionResult>(`/digital-twins/${twinId}/commands`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function executeTwinScenario(
  twinId: string,
  payload: { scenario_id: string; reset_before_run?: boolean }
): Promise<ExecuteScenarioResponse> {
  return apiRequest<ExecuteScenarioResponse>(`/digital-twins/${twinId}/execute-scenario`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchTwinInventory(twinId: string): Promise<TwinInventoryPosition[]> {
  return apiRequest<TwinInventoryPosition[]>(`/digital-twins/${twinId}/inventory`);
}

export async function fetchTwinOrders(twinId: string): Promise<TwinOrder[]> {
  return apiRequest<TwinOrder[]>(`/digital-twins/${twinId}/orders`);
}

export async function fetchTwinTraces(twinId: string): Promise<TwinTraceEvent[]> {
  return apiRequest<TwinTraceEvent[]>(`/digital-twins/${twinId}/traces`);
}

export async function runTwinInvariantAudit(twinId: string): Promise<AuditRunDetail> {
  return apiRequest<AuditRunDetail>(`/digital-twins/${twinId}/audit`, {
    method: "POST",
  });
}

export async function fetchTwinAudits(twinId: string): Promise<AuditRunDetail[]> {
  return apiRequest<AuditRunDetail[]>(`/digital-twins/${twinId}/audits`);
}

export async function fetchTwinAuditDetail(
  twinId: string,
  auditRunId: string
): Promise<AuditRunDetail> {
  return apiRequest<AuditRunDetail>(`/digital-twins/${twinId}/audits/${auditRunId}`);
}
