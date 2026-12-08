import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

const { mockUseAuth } = vi.hoisted(() => ({ mockUseAuth: vi.fn() }));
vi.mock("@/app/AuthProvider", () => ({ useAuth: mockUseAuth }));

import { LiveSimulationWorkspace } from "@/features/simulations/LiveSimulationWorkspace";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("LiveSimulationWorkspace", () => {
  it("renders backend status, shopper activity, and sanitized business events", async () => {
    mockUseAuth.mockReturnValue({
      user: { company_name: "UrbanStyle", is_demo: true, retailer_id: "retailer-1" },
    });
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      let data: unknown;
      if (url.endsWith("/status")) {
        data = {
          id: "simulation-1",
          name: "Weekend Sale simulation",
          campaign_id: "campaign-1",
          campaign_name: "Weekend Sale",
          status: "COMPLETED",
          current_stage: "COMPLETED",
          progress_pct: 100,
          simulation_mode: "VULNERABLE",
          seed: 42,
          verdict: "BLOCKED",
          total_events: 1,
          error_message: null,
          shopper_status_counts: { COMPLETED: 20 },
          created_at: "2026-12-08T10:00:00Z",
          started_at: "2026-12-08T10:00:00Z",
          analyzing_at: null,
          completed_at: "2026-12-08T10:01:00Z",
        };
      } else if (url.endsWith("/results")) {
        data = {
          total_shoppers: 20,
          completed_shoppers: 20,
          total_orders: 10,
          total_returns: 0,
          findings_count: 1,
          final_verdict: "BLOCKED",
          total_estimated_exposure_inr: "2499.00",
          findings: [],
        };
      } else if (url.endsWith("/findings")) {
        data = [
          {
            id: "finding-1",
            simulation_id: "simulation-1",
            severity: "critical",
            status: "open",
            title: "Selling price below product cost",
            description: "The deterministic margin check found a below-cost price.",
            expected_behavior: "Price should stay above cost.",
            actual_behavior: "Price fell below cost.",
          },
        ];
      } else if (url.endsWith("/events")) {
        data = [
          {
            id: "event-1",
            simulation_id: "simulation-1",
            shopper_id: "shopper-1",
            store_id: "store-web",
            sequence_num: 1,
            event_type: "shopper.command",
            channel_type: "ecommerce",
            command_name: "checkout",
            status: "success",
            payload: {},
            state_before: {},
            state_after: {},
            correlation_id: "event-c1",
            created_at: "2026-12-08T10:00:30Z",
          },
        ];
      } else if (url.endsWith("/shoppers")) {
        data = Array.from({ length: 20 }, (_, index) => {
          const number = String(index + 1).padStart(2, "0");
          return {
            id: `session-${number}`,
            simulation_id: "simulation-1",
            shopper_id: index === 0 ? "shopper-1" : `shopper-${number}`,
            customer_id: `CUST-CS-${number}`,
            persona_type: index % 2 === 0 ? "coupon_stacker" : "normal_shopper",
            active_channel: index % 2 === 0 ? "ecommerce" : "physical_store",
            status: "COMPLETED",
            tool_calls_count: index === 0 ? 4 : 2,
            goal_completed: true,
            completion_summary: "Completed shopper journey",
            error_count: 0,
            last_error: null,
            session_state: {},
            started_at: "2026-12-08T10:00:00Z",
            completed_at: "2026-12-08T10:00:30Z",
            display_name: `Demo Shopper ${index + 1}`,
            shopping_objective: "Test retail campaign",
          };
        });
      } else {
        throw new Error(`Unexpected request: ${url}`);
      }

      return new Response(
        JSON.stringify({
          success: true,
          data,
          meta: { correlation_id: "live-c1", timestamp: "2026-12-08T10:01:00Z" },
        }),
        { status: 200 }
      );
    });
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/simulations/simulation-1/live"]}>
          <Routes>
            <Route
              path="/simulations/:simulationId/live"
              element={<LiveSimulationWorkspace />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("BLOCKED")).toBeInTheDocument();
    expect(await screen.findByText("Demo Shopper 1")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: "AI shopper journeys (20)" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Live Business Simulation" })).toBeInTheDocument();
    expect(screen.getByText("Weekend Sale · Simulation ID: simulation-1")).toBeInTheDocument();
    expect(screen.getByText("checkout")).toBeInTheDocument();
    expect(screen.getByText("Selling price below product cost")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "View Findings" })).toBeInTheDocument();
    expect(screen.getByText("20 / 20")).toBeInTheDocument();
    expect(screen.getAllByText("Estimate, not realized loss")).toHaveLength(2);
    expect(fetchSpy.mock.calls.some(([input]) => String(input).endsWith("/reasoning"))).toBe(
      false
    );
  });

  it("streams backend shopper activity and confirms cancellation before sending it", async () => {
    mockUseAuth.mockReturnValue({
      user: { company_name: "UrbanStyle", is_demo: true, retailer_id: "retailer-1" },
    });
    let simulationStatus = "RUNNING";
    const streamEvent = {
      topic: "simulation-1",
      event_type: "shopper.tool_executed",
      sequence_num: 1,
      timestamp: "2026-12-08T10:00:30Z",
      payload: {
        record: {
          id: "stream-event-1",
          simulation_id: "simulation-1",
          shopper_id: "shopper-1",
          store_id: "store-web",
          sequence_num: 1,
          event_type: "shopper.tool_executed",
          channel_type: "ecommerce",
          command_name: "apply_coupon",
          status: "success",
          payload: { customer_id: "CUST-CS-01", tool_name: "apply_coupon" },
          state_before: {},
          state_after: {},
          correlation_id: "event-c1",
          created_at: "2026-12-08T10:00:30Z",
        },
      },
    };
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/stream?")) {
        const encoder = new TextEncoder();
        let streamController: ReadableStreamDefaultController<Uint8Array> | undefined;
        const body = new ReadableStream<Uint8Array>({
          start(controller) {
            streamController = controller;
            controller.enqueue(
              encoder.encode(`event: shopper.tool_executed\ndata: ${JSON.stringify(streamEvent)}\n\n`)
            );
          },
        });
        init?.signal?.addEventListener(
          "abort",
          () => streamController?.close(),
          { once: true }
        );
        return new Response(body, {
          headers: { "Content-Type": "text/event-stream" },
        });
      }

      let data: unknown;
      if (url.endsWith("/status")) {
        data = {
          id: "simulation-1",
          name: "Weekend Sale simulation",
          campaign_id: "campaign-1",
          campaign_name: "Weekend Sale",
          status: simulationStatus,
          current_stage: simulationStatus,
          progress_pct: 25,
          simulation_mode: "VULNERABLE",
          seed: 42,
          verdict: null,
          total_events: 2,
          error_message: null,
          shopper_status_counts: { RUNNING: 1 },
          created_at: "2026-12-08T10:00:00Z",
          started_at: "2026-12-08T10:00:00Z",
          analyzing_at: null,
          completed_at: null,
        };
      } else if (url.endsWith("/events") || url.endsWith("/findings")) {
        data = [];
      } else if (url.endsWith("/shoppers")) {
        data = [
          {
            id: "session-1",
            simulation_id: "simulation-1",
            shopper_id: "shopper-1",
            customer_id: "CUST-CS-01",
            persona_type: "coupon_stacker",
            active_channel: "ecommerce",
            status: "running",
            tool_calls_count: 0,
            goal_completed: false,
            completion_summary: "",
            error_count: 0,
            last_error: null,
            session_state: {},
            started_at: "2026-12-08T10:00:00Z",
            completed_at: null,
            display_name: "Demo Shopper 1",
            shopping_objective: "Test coupon stacking",
          },
        ];
      } else if (url.endsWith("/cancel")) {
        expect(init?.method).toBe("POST");
        simulationStatus = "CANCELLED";
        data = { id: "simulation-1", status: "CANCELLED" };
      } else {
        throw new Error(`Unexpected request: ${url}`);
      }

      return new Response(
        JSON.stringify({
          success: true,
          data,
          meta: { correlation_id: "live-c1", timestamp: "2026-12-08T10:01:00Z" },
        }),
        { status: 200 }
      );
    });
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/simulations/simulation-1/live"]}>
          <Routes>
            <Route
              path="/simulations/:simulationId/live"
              element={<LiveSimulationWorkspace />}
            />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>
    );

    expect(await screen.findByText("CUST-CS-01: applying coupon.")).toBeInTheDocument();
    expect((await screen.findAllByText("Live feed connected")).length).toBeGreaterThan(0);
    expect(screen.getByText(/Pause and resume are not available/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pause" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Resume" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "Cancel Simulation" }));
    expect(screen.getByText(/Cancel this simulation\?/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Confirm Cancel" }));

    await waitFor(() => {
      expect(fetchSpy.mock.calls.some(([input]) => String(input).endsWith("/cancel"))).toBe(true);
    });
  });
});
