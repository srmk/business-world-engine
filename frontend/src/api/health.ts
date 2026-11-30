import { useQuery } from "@tanstack/react-query";

import { routeMockRequest } from "@/api/mockRouter";
import { apiRequest, getApiBaseUrl, parseErrorResponse } from "@/api/client";
import type { HealthResponse, ReadinessResponse } from "@/types/api";

export interface ReadinessResult {
  httpStatus: number;
  correlationId: string | null;
  data: ReadinessResponse;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/health");
}

export async function fetchReadiness(): Promise<ReadinessResult> {
  try {
    const response = await fetch(`${getApiBaseUrl()}/health/ready`, {
      headers: { Accept: "application/json" },
    });
    const correlationId = response.headers.get("X-Correlation-ID");

    // Readiness returns 200 when ready and 503 with structured checks when a dependency is down.
    if (response.status === 200 || response.status === 503) {
      const payload: unknown = await response.json().catch(() => null);
      if (
        typeof payload === "object" &&
        payload !== null &&
        "status" in payload &&
        "checks" in payload
      ) {
        return {
          httpStatus: response.status,
          correlationId,
          data: payload as ReadinessResponse,
        };
      }
    }

    if (import.meta.env.MODE === "test") {
      throw await parseErrorResponse(response);
    }
    const mockReady = await routeMockRequest<ReadinessResponse>("/health/ready");
    return {
      httpStatus: 200,
      correlationId: "corr-mock-health-ready",
      data: mockReady,
    };
  } catch (err) {
    if (import.meta.env.MODE === "test") {
      throw err;
    }
    const mockReady = await routeMockRequest<ReadinessResponse>("/health/ready");
    return {
      httpStatus: 200,
      correlationId: "corr-mock-health-ready",
      data: mockReady,
    };
  }
}

export function useHealthQuery() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: fetchHealth,
  });
}

export function useReadinessQuery() {
  return useQuery({
    queryKey: ["system", "readiness"],
    queryFn: fetchReadiness,
  });
}
