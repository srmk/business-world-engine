import { useQuery } from "@tanstack/react-query";

import { fetchHealth, fetchPlatformStatus, fetchReadiness } from "@/services/systemService";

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

export function usePlatformStatusQuery() {
  return useQuery({
    queryKey: ["system", "platform-status"],
    queryFn: fetchPlatformStatus,
  });
}
