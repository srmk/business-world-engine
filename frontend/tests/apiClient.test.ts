import { describe, expect, it, vi } from "vitest";

import { ApiError, apiRequest, parseErrorResponse } from "@/api/client";

describe("API client error handling", () => {
  it("parses standardized backend error envelope and correlation ID", async () => {
    const response = new Response(
      JSON.stringify({
        error: {
          code: "NOT_FOUND",
          message: "Missing resource",
          details: [{ loc: ["path", "id"], message: "Invalid", type: "value_error" }],
          correlation_id: "corr-123",
        },
      }),
      {
        status: 404,
        headers: {
          "Content-Type": "application/json",
          "X-Correlation-ID": "corr-123",
        },
      }
    );

    const parsed = await parseErrorResponse(response);

    expect(parsed).toBeInstanceOf(ApiError);
    expect(parsed.status).toBe(404);
    expect(parsed.code).toBe("NOT_FOUND");
    expect(parsed.message).toBe("Missing resource");
    expect(parsed.correlationId).toBe("corr-123");
    expect(parsed.details).toHaveLength(1);
  });

  it("throws ApiError on failed apiRequest", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response("Internal Error", {
        status: 500,
        statusText: "Internal Server Error",
        headers: { "X-Correlation-ID": "corr-500" },
      })
    );

    await expect(apiRequest("/health")).rejects.toMatchObject({
      status: 500,
      code: "HTTP_500",
      correlationId: "corr-500",
    });

    fetchMock.mockRestore();
  });
});
