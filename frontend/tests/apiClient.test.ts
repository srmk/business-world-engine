import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, apiRequest, apiRequestWithMeta } from "@/services/apiClient";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("apiClient", () => {
  it("unwraps standardized ApiResponse envelopes cleanly", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          success: true,
          data: { status: "ok" },
          meta: { correlation_id: "corr-123", timestamp: "2026-12-08T00:00:00Z" },
        }),
        { status: 200, headers: { "X-Correlation-ID": "corr-123" } }
      )
    );

    const res = await apiRequestWithMeta<{ status: string }>("/health");
    expect(res.data.status).toBe("ok");
    expect(res.correlationId).toBe("corr-123");
  });

  it("throws ApiError on HTTP errors instead of falling back to mocks", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          success: false,
          error: {
            code: "GEMINI_NOT_CONFIGURED",
            message: "Gemini key is missing.",
            details: [],
            correlation_id: "corr-err-1",
          },
        }),
        { status: 503, headers: { "X-Correlation-ID": "corr-err-1" } }
      )
    );

    await expect(apiRequest("/health/ready")).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      code: "GEMINI_NOT_CONFIGURED",
      correlationId: "corr-err-1",
    } satisfies Partial<ApiError>);
  });
});
