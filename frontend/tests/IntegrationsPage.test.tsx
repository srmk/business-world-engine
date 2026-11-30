import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "@/features/auth/AuthContext";
import { IntegrationsPage } from "@/features/integrations/IntegrationsPage";

afterEach(() => {
  window.sessionStorage.clear();
  vi.restoreAllMocks();
});

describe("IntegrationsPage", () => {
  it("renders sources, quality warnings, and snapshots for authenticated tenant", async () => {
    window.sessionStorage.setItem("bwe.session.access_token", "valid-token");

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/me")) {
        return new Response(
          JSON.stringify({
            user: {
              id: "u-1",
              email: "ops@acme.example",
              full_name: "Ops Lead",
              is_active: true,
            },
            active_tenant: {
              id: "t-1",
              name: "Acme Retail",
              slug: "acme",
              status: "active",
              role_name: "tenant_admin",
            },
            permissions: ["integrations:read", "integrations:write", "canonical_data:read", "snapshots:write"],
            tenants: [],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/integrations")) {
        return new Response(
          JSON.stringify([
            {
              id: "c-1",
              tenant_id: "t-1",
              name: "Catalog CSV",
              source_type: "csv_file",
              canonical_domain: "products",
              status: "active",
              connection_health: "healthy",
              last_tested_at: null,
              last_successful_sync_at: "2026-11-30T10:00:00Z",
              config_metadata: {},
              created_at: "2026-11-30T09:00:00Z",
              updated_at: "2026-11-30T10:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/canonical/schemas")) {
        return new Response(
          JSON.stringify([
            {
              domain: "products",
              schema_version: "1.0.0",
              fields: [
                {
                  name: "source_product_id",
                  field_type: "string",
                  required: true,
                  description: "Product ID",
                },
              ],
            },
          ]),
          { status: 200 }
        );
      }
      if (url.endsWith("/canonical/data-quality")) {
        return new Response(
          JSON.stringify({
            tenant_id: "t-1",
            connection_health_summary: { healthy: 1 },
            last_successful_sync_at: "2026-11-30T10:00:00Z",
            data_freshness_hours: 0.5,
            required_field_completeness_pct: 98.5,
            record_rejection_rate_pct: 1.5,
            domain_coverage: { products: 25, inventory: 10 },
            referential_integrity_issues: [],
            temporal_warnings: [
              {
                code: "STALE_INVENTORY_VS_PRICING",
                severity: "warning",
                message: "Inventory lags pricing by > 24h",
                inventory_cutoff_at: null,
                comparison_cutoff_at: null,
              },
            ],
          }),
          { status: 200 }
        );
      }
      if (url.endsWith("/snapshots")) {
        return new Response(
          JSON.stringify([
            {
              id: "s-1",
              tenant_id: "t-1",
              name: "Holiday Baseline",
              status: "stale_warning",
              canonical_schema_version: "1.0.0",
              content_hash: "abcdef1234567890abcdef1234567890",
              included_sync_run_ids: [],
              source_cutoff_at: null,
              temporal_warnings: [],
              data_quality_summary: {},
              domain_counts: { products: 25 },
              currency_assumptions: "USD",
              timezone_assumptions: "UTC",
              created_at: "2026-11-30T10:05:00Z",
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
            <IntegrationsPage />
          </MemoryRouter>
        </AuthProvider>
      </QueryClientProvider>
    );

    await waitFor(() => {
      expect(screen.getByText("Catalog CSV")).toBeInTheDocument();
    });
    expect(screen.getByText("STALE_INVENTORY_VS_PRICING")).toBeInTheDocument();
    expect(screen.getByText("Holiday Baseline")).toBeInTheDocument();
    expect(screen.getByText("98.5%")).toBeInTheDocument();
  });
});
