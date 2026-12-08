import { apiRequest, apiRequestWithMeta } from "@/services/apiClient";
import type { LivenessData, PlatformStatusData, ReadinessData } from "@/types/api";

export async function fetchHealth(): Promise<LivenessData> {
  return apiRequest<LivenessData>("/health");
}

export async function fetchReadiness(): Promise<{
  data: ReadinessData;
  httpStatus: number;
  correlationId: string | null;
}> {
  return apiRequestWithMeta<ReadinessData>("/health/ready");
}

export async function fetchPlatformStatus(): Promise<PlatformStatusData> {
  return apiRequest<PlatformStatusData>("/system/status");
}
