import type { ApiErrorDetail, ApiErrorEnvelope, ApiResponse } from "@/types/api";
import { getAccessToken } from "@/services/authStorage";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetail[];
  readonly correlationId: string | null;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    correlationId?: string | null;
  }) {
    super(params.message);
    this.name = "ApiError";
    this.status = params.status;
    this.code = params.code;
    this.details = params.details ?? [];
    this.correlationId = params.correlationId ?? null;
  }
}

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}

function isErrorEnvelope(payload: unknown): payload is ApiErrorEnvelope {
  if (typeof payload !== "object" || payload === null || !("error" in payload)) {
    return false;
  }
  const err = (payload as { error: unknown }).error;
  return (
    typeof err === "object" &&
    err !== null &&
    "code" in err &&
    "message" in err &&
    typeof (err as { message: unknown }).message === "string"
  );
}

function isSuccessEnvelope<T>(payload: unknown): payload is ApiResponse<T> {
  return (
    typeof payload === "object" &&
    payload !== null &&
    "success" in payload &&
    (payload as { success: unknown }).success === true &&
    "data" in payload
  );
}

export async function parseErrorResponse(response: Response): Promise<ApiError> {
  const headerCorrelationId = response.headers.get("X-Correlation-ID");
  let payload: unknown = null;

  try {
    payload = await response.json();
  } catch {
    return new ApiError({
      status: response.status,
      code: `HTTP_${response.status}`,
      message: response.statusText || "Request failed with an unreadable response.",
      correlationId: headerCorrelationId,
    });
  }

  if (isErrorEnvelope(payload)) {
    return new ApiError({
      status: response.status,
      code: payload.error.code,
      message: payload.error.message,
      details: payload.error.details ?? [],
      correlationId: payload.error.correlation_id ?? headerCorrelationId,
    });
  }

  return new ApiError({
    status: response.status,
    code: `HTTP_${response.status}`,
    message: response.statusText || "Unexpected server response.",
    correlationId: headerCorrelationId,
  });
}

export async function apiRequestWithMeta<T>(
  path: string,
  init?: RequestInit
): Promise<{ data: T; httpStatus: number; correlationId: string | null }> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (init?.body && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const token = getAccessToken();
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${normalizedPath}`, {
    ...init,
    headers,
  });

  const headerCorrelationId = response.headers.get("X-Correlation-ID");

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return {
      data: undefined as T,
      httpStatus: response.status,
      correlationId: headerCorrelationId,
    };
  }

  const raw = (await response.json()) as unknown;
  if (isSuccessEnvelope<T>(raw)) {
    return {
      data: raw.data,
      httpStatus: response.status,
      correlationId: raw.meta?.correlation_id ?? headerCorrelationId,
    };
  }

  return {
    data: raw as T,
    httpStatus: response.status,
    correlationId: headerCorrelationId,
  };
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await apiRequestWithMeta<T>(path, init);
  return res.data;
}
