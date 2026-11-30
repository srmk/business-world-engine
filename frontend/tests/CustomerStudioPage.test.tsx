import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { CustomerStudioPage } from "@/features/customer-studio/CustomerStudioPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("CustomerStudioPage", () => {
  it("renders categories, previews generated personas, and displays saved library", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    const samplePayload = {
      name: "Coupon Stacker #1-412",
      category: "coupon_stacking",
      summary: "Attempts to combine multiple coupons in one order.",
      behavioral_traits: {
        purchase_frequency: "medium",
        price_sensitivity: "0.95",
        coupon_usage: "adversarial",
        impulse_buying: "0.20",
        loyalty_usage: "maximizer",
        return_tendency: "0.25",
        channel_preference: "omnichannel",
        shopping_time_preference: "peak_flash_sale",
        concurrency_aggression: 4,
      },
      intended_behaviors: ["Apply multiple coupons sequentially"],
      allowed_action_hints: ["add_to_cart", "apply_coupon", "checkout"],
      demographics: null,
    };

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-1",
              email: "qa@acme.example",
              full_name: "QA",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme",
              slug: "acme",
              status: "active",
              role_name: "qa_analyst",
            },
            permissions: ["personas:read", "personas:write", "personas:generate"],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/personas/categories")) {
        return new Response(
          JSON.stringify([
            { category: "coupon_stacking", description: "Attempts multiple coupons." },
            { category: "last_item_competitor", description: "Last unit contention." },
            { category: "baseline_normal", description: "Everyday shopper." },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/personas/generate")) {
        return new Response(
          JSON.stringify({
            provider: "deterministic_fixture",
            model_name: "fixture-v1",
            prompt_version: "1.0.0",
            generation_seed: 42,
            saved_to_library: false,
            generated_personas: [samplePayload],
            saved_records: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/personas")) {
        return new Response(
          JSON.stringify([
            {
              id: "p-1",
              tenant_id: "t-1",
              name: "Saved Shopper",
              category: "baseline_normal",
              source_type: "deterministic_fixture",
              is_selected: true,
              active_version_id: "pv-1",
              active_version: {
                id: "pv-1",
                persona_id: "p-1",
                version_number: 1,
                status: "approved",
                persona_payload: samplePayload,
                provider: "deterministic_fixture",
                model_name: "fixture-v1",
                prompt_version: "1.0.0",
                generation_seed: 42,
                content_hash: "abc",
                created_at: "2026-11-30T10:00:00Z",
              },
              created_at: "2026-11-30T10:00:00Z",
              updated_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <AuthProvider>
          <MemoryRouter>
            <CustomerStudioPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Saved Shopper")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Preview Personas" }));

    await waitFor(() => {
      expect(screen.getByText("Coupon Stacker #1-412")).toBeInTheDocument();
    });
  });
});
