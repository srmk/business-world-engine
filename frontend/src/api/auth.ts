import { apiRequest } from "@/api/client";
import type { AuthResponse, MeResponse, TenantSummary } from "@/types/api";

export interface RegisterInput {
  email: string;
  full_name: string;
  password: string;
  tenant_name: string;
}

export interface LoginInput {
  email: string;
  password: string;
  tenant_id?: string | null;
}

export async function registerAccount(payload: RegisterInput): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function loginAccount(payload: LoginInput): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function logoutAccount(): Promise<void> {
  await apiRequest<{ status: string }>("/auth/logout", {
    method: "POST",
  });
}

export async function fetchMe(): Promise<MeResponse> {
  return apiRequest<MeResponse>("/auth/me");
}

export async function switchTenantSession(tenantId: string): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/tenants/switch", {
    method: "POST",
    body: JSON.stringify({ tenant_id: tenantId }),
  });
}

export async function createTenantWorkspace(name: string): Promise<TenantSummary> {
  return apiRequest<TenantSummary>("/tenants", {
    method: "POST",
    body: JSON.stringify({ name }),
  });
}
