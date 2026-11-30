import { describe, expect, it } from "vitest";

import { routeMockRequest } from "@/api/mockRouter";
import type {
  BIDashboardResponse,
  BusinessLocation,
  BusinessProfile,
  FindingDetail,
  PersonaRecord,
  ReadinessAssessment,
  SalesChannel,
  ScenarioRecord,
  SimulationRunDetail,
  SimulationRunSummary,
} from "@/types/api";

describe("Lenskart Default Mock Data & Simulation Engine", () => {
  it("resolves default Lenskart profile and omnichannel locations", async () => {
    const profile = await routeMockRequest<BusinessProfile>("/business-profile");
    expect(profile.business_name).toContain("Lenskart");
    expect(profile.industry).toContain("Eyewear");

    const locations = await routeMockRequest<BusinessLocation[]>("/locations");
    expect(locations.length).toBeGreaterThanOrEqual(4);
    expect(locations.some((l) => l.code === "DELHI_CENTRAL_DC")).toBe(true);

    const channels = await routeMockRequest<SalesChannel[]>("/channels");
    expect(channels.some((c) => c.code === "WEB_IN")).toBe(true);
    expect(channels.some((c) => c.code === "POS_STORE")).toBe(true);
  });

  it("resolves Lenskart personas and scenarios", async () => {
    const personas = await routeMockRequest<PersonaRecord[]>("/personas");
    expect(personas.some((p) => p.name.includes("Priya"))).toBe(true);
    expect(personas.some((p) => p.name.includes("Gold VIP"))).toBe(true);

    const scenarios = await routeMockRequest<ScenarioRecord[]>("/scenarios");
    expect(scenarios.some((s) => s.name.includes("Gold Rush"))).toBe(true);
  });

  it("runs, pauses, resumes, and retrieves Lenskart simulations without error", async () => {
    const runs = await routeMockRequest<SimulationRunSummary[]>("/simulations");
    expect(runs.length).toBeGreaterThan(0);
    expect(runs[0].status).toBe("completed");

    const newRun = await routeMockRequest<SimulationRunDetail>("/simulations", {
      method: "POST",
      body: JSON.stringify({
        name: "Lenskart Unit Test Run",
        journey_count: 8,
        concurrency_level: 2,
        auto_start: false,
      }),
    });
    expect(newRun.id).toBeDefined();
    expect(newRun.status).toBe("queued");

    const started = await routeMockRequest<SimulationRunDetail>(`/simulations/${newRun.id}/start`, {
      method: "POST",
    });
    expect(started.status).toBe("running");

    const paused = await routeMockRequest<SimulationRunDetail>(`/simulations/${newRun.id}/pause`, {
      method: "POST",
    });
    expect(paused.status).toBe("paused");

    const resumed = await routeMockRequest<SimulationRunDetail>(`/simulations/${newRun.id}/resume`, {
      method: "POST",
    });
    expect(resumed.status).toBe("running");
  });

  it("reports READY verdict and zero critical findings for Lenskart campaign", async () => {
    const readiness = await routeMockRequest<ReadinessAssessment[]>("/readiness");
    expect(readiness[0].decision).toBe("READY");

    const findings = await routeMockRequest<FindingDetail[]>("/findings");
    expect(findings.every((f) => f.severity !== "critical")).toBe(true);

    const dashboard = await routeMockRequest<BIDashboardResponse>("/reports/dashboard");
    expect(dashboard.latest_readiness?.decision).toBe("READY");
    expect(dashboard.total_transactions).toBeGreaterThan(0);
  });
});
