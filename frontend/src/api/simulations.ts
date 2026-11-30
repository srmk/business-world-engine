import { apiRequest, getStoredAccessToken } from "@/api/client";
import { lenskartEngine } from "@/api/mockLenskartData";
import type { SimulationEventItem, SimulationRunDetail, SimulationRunSummary } from "@/types/api";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

export async function fetchSimulations(): Promise<SimulationRunSummary[]> {
  return apiRequest<SimulationRunSummary[]>("/simulations");
}

export async function fetchSimulationDetail(runId: string): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>(`/simulations/${runId}`);
}

export async function createSimulation(payload: {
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
  auto_start?: boolean;
  idempotency_key?: string;
}): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>("/simulations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function startSimulation(runId: string): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>(`/simulations/${runId}/start`, { method: "POST" });
}

export async function pauseSimulation(runId: string): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>(`/simulations/${runId}/pause`, { method: "POST" });
}

export async function resumeSimulation(runId: string): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>(`/simulations/${runId}/resume`, { method: "POST" });
}

export async function cancelSimulation(runId: string): Promise<SimulationRunDetail> {
  return apiRequest<SimulationRunDetail>(`/simulations/${runId}/cancel`, { method: "POST" });
}

export async function fetchSimulationEvents(runId: string): Promise<SimulationEventItem[]> {
  return apiRequest<SimulationEventItem[]>(`/simulations/${runId}/events`);
}

export function subscribeSimulationStream(
  runId: string,
  onFrame: (frame: Record<string, unknown>) => void
): () => void {
  const unsubscribeMock = lenskartEngine.subscribeStream(runId, onFrame);
  const controller = new AbortController();
  const token = getStoredAccessToken();

  void (async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/simulations/${runId}/stream`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        signal: controller.signal,
      });
      if (!response.ok || !response.body) return;
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
          const dataLine = block.split("\n").find((l) => l.startsWith("data: "));
          if (dataLine) {
            try {
              onFrame(JSON.parse(dataLine.slice(6)) as Record<string, unknown>);
            } catch {
              // Ignore malformed SSE frame
            }
          }
        }
      }
    } catch {
      // Ignore abort / stream close
    }
  })();

  return () => {
    controller.abort();
    unsubscribeMock();
  };
}
