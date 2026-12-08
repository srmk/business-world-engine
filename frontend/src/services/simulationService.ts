import { getAccessToken } from "@/services/authStorage";
import { apiRequest, getApiBaseUrl, parseErrorResponse } from "@/services/apiClient";
import type {
  PublicSimulationEvent,
  SimulationCheckResult,
  SimulationFixHistoryEntry,
  SimulationReviewValidation,
  SimulationFindingSummary,
  SimulationResultsSummary,
  SimulationShopperActivity,
  SimulationStatusSummary,
  SimulationSummary,
  SimulationStreamEvent,
} from "@/types/api";

export interface SimulationActivity extends SimulationSummary {
  findings: SimulationFindingSummary[];
}

export interface SimulationDashboardData {
  simulations: SimulationActivity[];
  openCriticalFindings: number;
}

export function fetchSimulations(): Promise<SimulationSummary[]> {
  return apiRequest<SimulationSummary[]>("/simulations");
}

export function fetchSimulationDetails(simulationId: string): Promise<SimulationSummary> {
  return apiRequest<SimulationSummary>(`/simulations/${simulationId}`);
}

export function fetchSimulationChecks(simulationId: string): Promise<SimulationCheckResult[]> {
  return apiRequest<SimulationCheckResult[]>(`/simulations/${simulationId}/checks`);
}

export function fetchSimulationFixHistory(
  simulationId: string
): Promise<SimulationFixHistoryEntry[]> {
  return apiRequest<SimulationFixHistoryEntry[]>(`/simulations/${simulationId}/fixes`);
}

export function decideSimulationFix(
  simulationId: string,
  findingId: string,
  decision: "approve" | "reject"
): Promise<SimulationFixHistoryEntry> {
  return apiRequest<SimulationFixHistoryEntry>(
    `/simulations/${simulationId}/findings/${findingId}/decision`,
    {
      method: "POST",
      body: JSON.stringify({ decision }),
    }
  );
}

export function retestSimulation(simulationId: string): Promise<SimulationSummary> {
  return apiRequest<SimulationSummary>(`/simulations/${simulationId}/retest`, {
    method: "POST",
  });
}

export function fetchSimulationFindings(
  simulationId: string
): Promise<SimulationFindingSummary[]> {
  return apiRequest<SimulationFindingSummary[]>(`/simulations/${simulationId}/findings`);
}

export function fetchSimulationResults(
  simulationId: string
): Promise<SimulationResultsSummary> {
  return apiRequest<SimulationResultsSummary>(`/simulations/${simulationId}/results`);
}

export function startSimulation(payload: {
  name: string;
  shopper_count: number;
  execute_in_background: boolean;
  campaign_id?: string;
  simulation_mode?: "FIXED" | "VULNERABLE";
  concurrency_level?: number;
  max_tool_calls_per_shopper?: number;
  seed?: number;
  reset_sandbox_state?: boolean;
}): Promise<SimulationSummary> {
  return apiRequest<SimulationSummary>("/simulations/start", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function validateSimulationReview(payload: {
  campaign_id: string;
}): Promise<SimulationReviewValidation> {
  return apiRequest<SimulationReviewValidation>("/simulations/review/validate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function launchReviewedSimulation(payload: {
  name: string;
  shopper_count: number;
  execute_in_background: boolean;
  campaign_id: string;
  simulation_mode: "FIXED" | "VULNERABLE";
  concurrency_level: number;
  max_tool_calls_per_shopper: number;
  seed: number;
  reset_sandbox_state: boolean;
  inject_price_anomaly?: boolean;
  injected_anomaly_price?: string;
}): Promise<SimulationSummary> {
  return apiRequest<SimulationSummary>("/simulations/review/launch", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchSimulationStatus(simulationId: string): Promise<SimulationStatusSummary> {
  return apiRequest<SimulationStatusSummary>(`/simulations/${simulationId}/status`);
}

export function fetchSimulationEvents(simulationId: string): Promise<PublicSimulationEvent[]> {
  return apiRequest<PublicSimulationEvent[]>(`/simulations/${simulationId}/events`);
}

export function fetchSimulationShoppers(
  simulationId: string
): Promise<SimulationShopperActivity[]> {
  return apiRequest<SimulationShopperActivity[]>(`/simulations/${simulationId}/shoppers`);
}

export function cancelSimulation(simulationId: string): Promise<SimulationSummary> {
  return apiRequest<SimulationSummary>(`/simulations/${simulationId}/cancel`, {
    method: "POST",
  });
}

function isSimulationStreamEvent(value: unknown): value is SimulationStreamEvent {
  if (typeof value !== "object" || value === null) return false;
  const event = value as Record<string, unknown>;
  return (
    typeof event.topic === "string" &&
    typeof event.event_type === "string" &&
    (typeof event.sequence_num === "number" || event.sequence_num === null) &&
    typeof event.payload === "object" &&
    event.payload !== null &&
    typeof event.timestamp === "string"
  );
}

export async function readSimulationEventStream(
  simulationId: string,
  sinceSequence: number,
  signal: AbortSignal,
  onConnected: () => void,
  onEvent: (event: SimulationStreamEvent) => void
): Promise<void> {
  const headers = new Headers({ Accept: "text/event-stream" });
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const query = new URLSearchParams({ since_sequence: String(sinceSequence) });
  const response = await fetch(
    `${getApiBaseUrl()}/simulations/${simulationId}/stream?${query.toString()}`,
    { headers, signal }
  );
  if (!response.ok) throw await parseErrorResponse(response);
  if (!response.body) throw new Error("The simulation event stream returned no response body.");
  onConnected();

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      const frames = buffer.split(/\r?\n\r?\n/);
      buffer = frames.pop() ?? "";

      for (const frame of frames) {
        const data = frame
          .split(/\r?\n/)
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trimStart())
          .join("\n");
        if (!data) continue;

        const parsed: unknown = JSON.parse(data);
        if (!isSimulationStreamEvent(parsed)) {
          throw new Error("The simulation event stream returned an invalid event.");
        }
        onEvent(parsed);
      }

      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}

export async function fetchSimulationDashboardData(): Promise<SimulationDashboardData> {
  const simulations = await fetchSimulations();
  const findingGroups = await Promise.all(
    simulations.map((simulation) => fetchSimulationFindings(simulation.id))
  );
  const activity = simulations.map((simulation, index) => ({
    ...simulation,
    findings: findingGroups[index],
  }));
  const openCriticalFindings = findingGroups
    .flat()
    .filter(
      (finding) =>
        finding.status.toLowerCase() === "open" &&
        finding.severity.toLowerCase() === "critical"
    ).length;

  return { simulations: activity, openCriticalFindings };
}
