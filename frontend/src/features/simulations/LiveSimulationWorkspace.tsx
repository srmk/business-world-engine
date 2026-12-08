import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowLeft,
  CircleAlert,
  LoaderCircle,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  cancelSimulation,
  fetchSimulationEvents,
  fetchSimulationFindings,
  fetchSimulationResults,
  fetchSimulationShoppers,
  fetchSimulationStatus,
  readSimulationEventStream,
} from "@/services/simulationService";
import type {
  PublicSimulationEvent,
  SimulationFindingSummary,
  SimulationShopperActivity,
  SimulationStreamEvent,
} from "@/types/api";
import { formatUtcTimestamp } from "@/utils/format";

const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED", "INCONCLUSIVE"]);
const LIVE_EVENT_LIMIT = 300;
const ACTION_LABELS: Record<string, string> = {
  add_to_cart: "Adding to cart",
  apply_coupon: "Applying coupon",
  browse_products: "Browsing products",
  check_inventory: "Checking inventory",
  check_loyalty_points: "Checking loyalty",
  redeem_points: "Redeeming loyalty points",
  request_refund: "Requesting refund",
  request_return: "Initiating return",
  search_products: "Browsing products",
  view_campaign: "Reviewing campaign",
  view_product: "Viewing product",
  purchase_product: "Purchasing",
};

type StreamConnection = "connecting" | "connected" | "reconnecting" | "closed";

function asObject(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function stringValue(value: unknown, fallback: string): string {
  return typeof value === "string" && value.length ? value : fallback;
}

function toPublicEvent(
  event: SimulationStreamEvent,
  simulationId: string
): PublicSimulationEvent | null {
  if (event.sequence_num === null || !Number.isInteger(event.sequence_num)) return null;

  const streamPayload = asObject(event.payload) ?? {};
  const record = asObject(streamPayload.record);
  if (record && typeof record.id === "string") {
    return {
      id: record.id,
      simulation_id: stringValue(record.simulation_id, simulationId),
      shopper_id: typeof record.shopper_id === "string" ? record.shopper_id : null,
      store_id: typeof record.store_id === "string" ? record.store_id : null,
      sequence_num:
        typeof record.sequence_num === "number" ? record.sequence_num : event.sequence_num,
      event_type: stringValue(record.event_type, event.event_type),
      channel_type: stringValue(record.channel_type, "system"),
      command_name: stringValue(record.command_name, event.event_type),
      status: stringValue(record.status, "recorded"),
      payload: asObject(record.payload) ?? {},
      state_before: asObject(record.state_before) ?? {},
      state_after: asObject(record.state_after) ?? {},
      correlation_id: stringValue(record.correlation_id, ""),
      created_at: stringValue(record.created_at, event.timestamp),
    };
  }

  return {
    id: `${simulationId}-stream-${event.sequence_num}`,
    simulation_id: simulationId,
    shopper_id: typeof streamPayload.shopper_id === "string" ? streamPayload.shopper_id : null,
    store_id: typeof streamPayload.store_id === "string" ? streamPayload.store_id : null,
    sequence_num: event.sequence_num,
    event_type: event.event_type,
    channel_type: stringValue(streamPayload.channel_type, "system"),
    command_name: stringValue(
      streamPayload.command_name ?? streamPayload.tool_name,
      event.event_type
    ),
    status: streamPayload.ok === false ? "failed" : stringValue(streamPayload.status, "recorded"),
    payload: streamPayload,
    state_before: {},
    state_after: {},
    correlation_id: "",
    created_at: event.timestamp,
  };
}

function mergeEvents(
  current: PublicSimulationEvent[],
  incoming: PublicSimulationEvent[]
): PublicSimulationEvent[] {
  const byId = new Map(current.map((event) => [event.id, event]));
  for (const event of incoming) byId.set(event.id, event);
  return [...byId.values()]
    .sort((left, right) => Date.parse(left.created_at) - Date.parse(right.created_at))
    .slice(-LIVE_EVENT_LIMIT);
}

function formatStatus(status: string): string {
  const normalized = status.toUpperCase();
  const labels: Record<string, string> = {
    CREATED: "Queued",
    INITIALIZING: "Initializing",
    RUNNING: "Running",
    ANALYZING: "Analyzing results",
    COMPLETED: "Completed",
    FAILED: "Failed",
    CANCELLED: "Cancelled",
    INCONCLUSIVE: "Inconclusive",
  };
  return labels[normalized] ?? status.replace(/_/g, " ");
}

function statusVariant(status: string): "success" | "destructive" | "warning" | "outline" {
  const normalized = status.toUpperCase();
  if (normalized === "COMPLETED") return "success";
  if (normalized === "FAILED") return "destructive";
  if (normalized === "CANCELLED" || normalized === "INCONCLUSIVE") return "warning";
  return "outline";
}

function actionLabel(commandName: string): string {
  return ACTION_LABELS[commandName] ?? commandName.replace(/_/g, " ");
}

function eventShopper(
  event: PublicSimulationEvent,
  shoppers: SimulationShopperActivity[]
): SimulationShopperActivity | undefined {
  if (event.shopper_id) {
    const byId = shoppers.find((shopper) => shopper.shopper_id === event.shopper_id);
    if (byId) return byId;
  }
  const customerId = event.payload.customer_id;
  return typeof customerId === "string"
    ? shoppers.find((shopper) => shopper.customer_id === customerId)
    : undefined;
}

function eventDescription(
  event: PublicSimulationEvent,
  shoppers: SimulationShopperActivity[]
): string {
  const normalizedStatus = event.status.toLowerCase();
  const shopper = eventShopper(event, shoppers);
  const shopperLabel =
    shopper?.customer_id ??
    (typeof event.payload.customer_id === "string" ? event.payload.customer_id : null);

  if (event.event_type.startsWith("simulation.")) {
    return `Simulation ${formatStatus(event.event_type.slice("simulation.".length))}.`;
  }
  if (!shopperLabel) return actionLabel(event.command_name);
  const action = actionLabel(event.command_name).toLowerCase();
  return normalizedStatus === "failed"
    ? `${shopperLabel}: ${action} failed.`
    : `${shopperLabel}: ${action}.`;
}

function shopperEvents(
  shopper: SimulationShopperActivity,
  events: PublicSimulationEvent[],
  shoppers: SimulationShopperActivity[]
): PublicSimulationEvent[] {
  return events.filter((event) => eventShopper(event, shoppers)?.id === shopper.id);
}

function shopperActivity(
  shopper: SimulationShopperActivity,
  events: PublicSimulationEvent[],
  shoppers: SimulationShopperActivity[]
): string {
  const latestEvent = shopperEvents(shopper, events, shoppers).at(-1);
  if (latestEvent) {
    const label = actionLabel(latestEvent.command_name);
    return latestEvent.status.toLowerCase() === "failed" ? `Action failed: ${label}` : label;
  }

  const status = shopper.status.toLowerCase();
  if (status === "pending") return "Waiting to start";
  if (status === "running") return "In journey";
  if (status === "completed") return "Journey completed";
  return status.replace(/_/g, " ");
}

function formatCurrency(value: string, currency: string): string {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) return `${value} ${currency}`;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(parsed);
}

function formatElapsed(startedAt: string | null, endedAt: string | null, now: number): string {
  if (!startedAt) return "Not started";
  const start = Date.parse(startedAt);
  const end = endedAt ? Date.parse(endedAt) : now;
  if (!Number.isFinite(start) || !Number.isFinite(end) || end < start) return "Unavailable";
  const seconds = Math.floor((end - start) / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = seconds % 60;
  return hours
    ? `${hours}h ${minutes}m ${remainingSeconds}s`
    : `${minutes}m ${remainingSeconds}s`;
}

function connectionLabel(connection: StreamConnection): string {
  const labels: Record<StreamConnection, string> = {
    connecting: "Connecting to live feed",
    connected: "Live feed connected",
    reconnecting: "Reconnecting",
    closed: "Live feed stopped",
  };
  return labels[connection];
}

function severityVariant(severity: string): "destructive" | "warning" | "outline" {
  const normalized = severity.toLowerCase();
  if (normalized === "critical") return "destructive";
  if (normalized === "high") return "warning";
  return "outline";
}

function MetricCard({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <Card>
      <CardContent className="pt-5">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-xl font-semibold">{value}</p>
        {detail ? <p className="mt-1 text-xs text-muted-foreground">{detail}</p> : null}
      </CardContent>
    </Card>
  );
}

function countActionEvents({
  events,
  commandNames,
  channel,
}: {
  events: PublicSimulationEvent[];
  commandNames: string[];
  channel: string;
}): number {
  return events.filter(
    (event) =>
      event.channel_type === channel &&
      commandNames.includes(event.command_name) &&
      event.status.toLowerCase() === "success"
  ).length;
}

export function LiveSimulationWorkspace() {
  const { simulationId } = useParams();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const queryClient = useQueryClient();
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const enabled = isDemo && Boolean(simulationId);
  const [liveEvents, setLiveEvents] = useState<PublicSimulationEvent[]>([]);
  const [streamConnection, setStreamConnection] = useState<StreamConnection>("connecting");
  const [streamError, setStreamError] = useState<string | null>(null);
  const [confirmCancel, setConfirmCancel] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const lastSequenceRef = useRef(0);

  const statusQuery = useQuery({
    queryKey: ["simulation-status", simulationId],
    queryFn: () => fetchSimulationStatus(simulationId!),
    enabled,
    refetchInterval: (query) => {
      const currentStatus = query.state.data?.status.toUpperCase() ?? "";
      return TERMINAL_STATUSES.has(currentStatus) ? false : 2500;
    },
  });
  const status = statusQuery.data;
  const normalizedStatus = status?.status.toUpperCase() ?? "";
  const isTerminal = TERMINAL_STATUSES.has(normalizedStatus);
  const isCompleted = normalizedStatus === "COMPLETED";
  const eventsQuery = useQuery({
    queryKey: ["simulation-events", simulationId],
    queryFn: () => fetchSimulationEvents(simulationId!),
    enabled,
  });
  const shoppersQuery = useQuery({
    queryKey: ["simulation-shoppers", simulationId],
    queryFn: () => fetchSimulationShoppers(simulationId!),
    enabled,
    refetchInterval: isTerminal ? false : 2500,
  });
  const findingsQuery = useQuery({
    queryKey: ["simulation-findings", simulationId],
    queryFn: () => fetchSimulationFindings(simulationId!),
    enabled,
    refetchInterval: isTerminal ? false : 5000,
  });
  const resultsQuery = useQuery({
    queryKey: ["simulation-results", simulationId],
    queryFn: () => fetchSimulationResults(simulationId!),
    enabled: enabled && isCompleted,
    retry: false,
  });
  const cancelMutation = useMutation({
    mutationFn: () => cancelSimulation(simulationId!),
    onSuccess: async () => {
      setConfirmCancel(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["simulation-status", simulationId] }),
        queryClient.invalidateQueries({ queryKey: ["simulation-shoppers", simulationId] }),
        queryClient.invalidateQueries({ queryKey: ["simulation-events", simulationId] }),
      ]);
    },
  });

  useEffect(() => {
    lastSequenceRef.current = 0;
    setLiveEvents([]);
    setStreamConnection("connecting");
    setStreamError(null);
    setConfirmCancel(false);
  }, [simulationId]);

  useEffect(() => {
    if (eventsQuery.data) {
      setLiveEvents((current) => mergeEvents(current, eventsQuery.data ?? []));
    }
  }, [eventsQuery.data]);

  useEffect(() => {
    if (!enabled || isTerminal || !simulationId) {
      setStreamConnection("closed");
      return;
    }

    let active = true;
    let retryTimer: number | undefined;
    let resolveRetry: (() => void) | null = null;
    let controller: AbortController | undefined;

    const connect = async () => {
      let attempt = 0;
      while (active) {
        controller = new AbortController();
        setStreamConnection(attempt === 0 ? "connecting" : "reconnecting");
        try {
          await readSimulationEventStream(
            simulationId,
            lastSequenceRef.current,
            controller.signal,
            () => {
              attempt = 0;
              setStreamConnection("connected");
              setStreamError(null);
            },
            (streamEvent) => {
              const sequence = streamEvent.sequence_num;
              if (sequence === null || sequence <= lastSequenceRef.current) return;
              lastSequenceRef.current = sequence;
              const event = toPublicEvent(streamEvent, simulationId);
              if (event) setLiveEvents((current) => mergeEvents(current, [event]));
              setStreamConnection("connected");
              setStreamError(null);
              if (
                streamEvent.event_type === "simulation.completed" ||
                streamEvent.event_type === "simulation.failed" ||
                streamEvent.event_type === "simulation.cancelled"
              ) {
                void queryClient.invalidateQueries({
                  queryKey: ["simulation-status", simulationId],
                });
              }
            }
          );
          if (!active) return;
          throw new Error("The live event stream ended unexpectedly.");
        } catch (error) {
          if (!active || controller.signal.aborted) return;
          setStreamError(error instanceof Error ? error.message : "Live event stream failed.");
          setStreamConnection("reconnecting");
        }

        const delay = Math.min(8000, 1000 * 2 ** attempt);
        attempt += 1;
        await new Promise<void>((resolve) => {
          resolveRetry = resolve;
          retryTimer = window.setTimeout(() => {
            resolveRetry = null;
            resolve();
          }, delay);
        });
      }
    };

    void connect();
    return () => {
      active = false;
      controller?.abort();
      if (retryTimer !== undefined) window.clearTimeout(retryTimer);
      resolveRetry?.();
    };
  }, [enabled, isTerminal, queryClient, simulationId]);

  useEffect(() => {
    if (!status?.started_at || isTerminal) return;
    const interval = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(interval);
  }, [isTerminal, status?.started_at]);

  const shoppers = shoppersQuery.data ?? [];
  const events = liveEvents;
  const findings: SimulationFindingSummary[] =
    findingsQuery.data?.length
      ? findingsQuery.data
      : resultsQuery.data?.findings ?? findingsQuery.data ?? [];
  const detectedIssueCount = resultsQuery.data?.findings_count ?? findings.length;
  const recentEvents = useMemo(() => [...events].reverse().slice(0, 60), [events]);
  const runningShopperCount = Object.entries(status?.shopper_status_counts ?? {})
    .filter(([state]) => state.toLowerCase() === "running")
    .reduce((count, [, value]) => count + value, 0);
  const completedShopperCount =
    resultsQuery.data?.completed_shoppers ??
    Object.entries(status?.shopper_status_counts ?? {})
      .filter(([state]) => state.toLowerCase() === "completed")
      .reduce((count, [, value]) => count + value, 0);
  const orderCount =
    resultsQuery.data?.total_orders ??
    events.filter(
      (event) =>
        event.command_name === "purchase_product" && event.status.toLowerCase() === "success"
    ).length;
  const returnCount =
    resultsQuery.data?.total_returns ??
    events.filter(
      (event) =>
        event.command_name === "request_return" && event.status.toLowerCase() === "success"
    ).length;

  if (!isDemo) {
    return (
      <Alert variant="warning">
        <AlertTitle>Live simulation is not available for this retailer yet</AlertTitle>
        <AlertDescription>
          Simulation monitoring is currently limited to the UrbanStyle demo environment.
        </AlertDescription>
      </Alert>
    );
  }
  if (!simulationId) {
    return (
      <EmptyState
        title="Simulation ID is missing"
        description="Open a simulation from the review flow or simulation history."
        action={<Button onClick={() => navigate("/simulations")}>Simulation history</Button>}
      />
    );
  }
  if (statusQuery.isLoading) return <LoadingState label="Loading live simulation status" />;
  if (statusQuery.error instanceof Error) {
    return (
      <ErrorState
        title="Unable to load simulation status"
        message={statusQuery.error.message}
        onRetry={() => void statusQuery.refetch()}
      />
    );
  }
  if (!status) return null;

  const shopperStatus = (shopper: SimulationShopperActivity) => shopper.status.toLowerCase();
  const countChannel = (channel: string, states: string[]) =>
    shoppers.filter(
      (shopper) =>
        shopper.active_channel === channel && states.includes(shopperStatus(shopper))
    ).length;
  const estimatedExposure = resultsQuery.data?.total_estimated_exposure_inr;
  const reservationEvents = events.filter((event) =>
    /reserve/i.test(event.command_name)
  ).length;
  const elapsed = formatElapsed(status.started_at, status.completed_at, now);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-primary">UrbanStyle · Demo Environment</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Live Business Simulation</h1>
          <p className="mt-1 break-all text-sm text-muted-foreground">
            {status.campaign_name ?? "Campaign"} · Simulation ID: {simulationId}
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
            <span>Started: {status.started_at ? formatUtcTimestamp(status.started_at) : "Not started"}</span>
            <span>Elapsed: {elapsed}</span>
            <span>Created: {formatUtcTimestamp(status.created_at)}</span>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={statusVariant(status.status)}>{formatStatus(status.status)}</Badge>
          <Badge variant={streamConnection === "connected" ? "success" : "outline"}>
            {connectionLabel(streamConnection)}
          </Badge>
          <Button
            variant="outline"
            onClick={() => navigate(`/simulations/review?campaignId=${encodeURIComponent(status.campaign_id)}`)}
          >
            View Configuration
          </Button>
          <Button variant="outline" onClick={() => navigate("/simulations")}>
            <ArrowLeft className="h-4 w-4" />
            Simulation history
          </Button>
        </div>
      </header>

      {status.status.toUpperCase() === "FAILED" && status.error_message ? (
        <Alert variant="destructive">
          <CircleAlert className="mr-2 inline h-4 w-4" />
          <AlertTitle className="inline">Simulation failed</AlertTitle>
          <AlertDescription>{status.error_message}</AlertDescription>
        </Alert>
      ) : null}
      {streamError && streamConnection === "reconnecting" ? (
        <Alert variant="warning">
          <AlertTitle>Live feed connection interrupted</AlertTitle>
          <AlertDescription>
            {streamError} Reconnecting automatically; lifecycle and shopper snapshots continue to
            refresh from the backend.
          </AlertDescription>
        </Alert>
      ) : null}
      {shoppersQuery.error instanceof Error ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to refresh shopper activity</AlertTitle>
          <AlertDescription>{shoppersQuery.error.message}</AlertDescription>
        </Alert>
      ) : null}
      {cancelMutation.error instanceof Error ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to cancel simulation</AlertTitle>
          <AlertDescription>{cancelMutation.error.message}</AlertDescription>
        </Alert>
      ) : null}

      <section aria-label="Live simulation key performance indicators" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-6">
        <MetricCard label="Active shoppers" value={String(runningShopperCount)} />
        <MetricCard label="Completed journeys" value={String(completedShopperCount)} />
        <MetricCard label="Orders created" value={String(orderCount)} />
        <MetricCard label="Returns processed" value={String(returnCount)} />
        <MetricCard
          label="Business issues detected"
          value={
            findingsQuery.isLoading && !resultsQuery.data
              ? "Loading"
              : String(detectedIssueCount)
          }
          detail={isTerminal ? "Backend findings" : "Reported so far"}
        />
        <MetricCard
          label="Estimated risk exposure"
          value={
            estimatedExposure !== undefined
              ? formatCurrency(estimatedExposure, "INR")
              : resultsQuery.error
                ? "Unavailable"
                : "Pending"
          }
          detail="Estimate, not realized loss"
        />
      </section>

      <section className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(280px,1fr)]">
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Activity className="h-5 w-5" />
                AI shopper journeys ({shoppers.length})
              </CardTitle>
              <CardDescription>
                Persona, channel, actions, and latest activity reported by the simulation runtime.
              </CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                void statusQuery.refetch();
                void shoppersQuery.refetch();
                void eventsQuery.refetch();
                void findingsQuery.refetch();
              }}
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </Button>
          </CardHeader>
          <CardContent>
            {shoppersQuery.isLoading ? (
              <LoadingState label="Loading actual shopper sessions" />
            ) : shoppers.length ? (
              <div className="grid max-h-[680px] gap-3 overflow-y-auto pr-1 sm:grid-cols-2 2xl:grid-cols-3">
                {shoppers.map((shopper) => {
                  const activityEvents = shopperEvents(shopper, events, shoppers);
                  const lastEvent = activityEvents.at(-1);
                  const actionCount = Math.max(shopper.tool_calls_count, activityEvents.length);
                  return (
                    <article key={shopper.id} className="rounded-lg border p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <h3 className="font-semibold">
                            {shopper.display_name || shopper.customer_id}
                          </h3>
                          <p className="font-mono text-xs text-muted-foreground">
                            {shopper.customer_id}
                          </p>
                        </div>
                      </div>
                      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-xs">
                        <div>
                          <dt className="text-muted-foreground">Persona</dt>
                          <dd className="mt-0.5 font-medium">
                            {shopper.persona_type.replace(/_/g, " ")}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Channel</dt>
                          <dd className="mt-0.5 font-medium">
                            {shopper.active_channel.replace(/_/g, " ")}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Current activity</dt>
                          <dd className="mt-0.5 font-medium">
                            {shopperActivity(shopper, events, shoppers)}
                          </dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Actions</dt>
                          <dd className="mt-0.5 font-medium">{actionCount}</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">Journey status</dt>
                          <dd className="mt-0.5">
                            <Badge
                              variant={
                                shopper.status.toLowerCase() === "failed"
                                  ? "destructive"
                                  : "outline"
                              }
                            >
                              {shopper.status.replace(/_/g, " ")}
                            </Badge>
                          </dd>
                        </div>
                      </dl>
                      <p className="mt-3 border-t pt-2 text-xs text-muted-foreground">
                        Last event:{" "}
                        {lastEvent
                          ? `${actionLabel(lastEvent.command_name)} · ${formatUtcTimestamp(lastEvent.created_at)}`
                          : "No event reported"}
                      </p>
                    </article>
                  );
                })}
              </div>
            ) : (
              <EmptyState
                title="Shopper sessions are not available yet"
                description="The run record exists, but the backend has not returned its shopper sessions."
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Business risk alerts</CardTitle>
            <CardDescription>
              Only deterministic findings returned by the backend appear here.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {findingsQuery.error instanceof Error && !resultsQuery.data ? (
              <Alert variant="destructive">
                <AlertTitle>Unable to load detected findings</AlertTitle>
                <AlertDescription>{findingsQuery.error.message}</AlertDescription>
              </Alert>
            ) : findingsQuery.isLoading && findings.length === 0 ? (
              <LoadingState label="Loading detected business findings" />
            ) : findings.length ? (
              findings.map((finding) => (
                <div key={finding.id} className="rounded-md border p-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge variant={severityVariant(finding.severity)}>{finding.severity}</Badge>
                    <Badge variant="outline">{finding.status}</Badge>
                  </div>
                  <p className="mt-2 text-sm font-medium">{finding.title}</p>
                  <p className="mt-1 text-xs text-muted-foreground">{finding.description}</p>
                </div>
              ))
            ) : (
              <div className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
                {isTerminal
                  ? "The backend reported no findings for this simulation."
                  : "No business risk alerts have been reported by the backend yet."}
              </div>
            )}
          </CardContent>
        </Card>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        {(["ecommerce", "physical_store"] as const).map((channel) => {
          const label = channel === "ecommerce" ? "Ecommerce" : "Physical Store";
          const channelShoppers = shoppers.filter((shopper) => shopper.active_channel === channel);
          const orders = countActionEvents({
            events,
            commandNames: ["purchase_product"],
            channel,
          });
          const couponActions = countActionEvents({ events, commandNames: ["apply_coupon"], channel });
          const stockReservations = countActionEvents({
            events,
            commandNames: ["reserve_stock", "reserve_inventory"],
            channel,
          });
          return (
            <Card key={channel}>
              <CardHeader>
                <CardTitle>{label}</CardTitle>
                <CardDescription>
                  {channelShoppers.length} assigned shoppers ·{" "}
                  {countChannel(channel, ["running"])} active ·{" "}
                  {countChannel(channel, ["completed"])} completed
                </CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 text-sm">
                <div className="rounded-md bg-muted/40 p-3">
                  <p className="text-xs text-muted-foreground">Successful orders</p>
                  <p className="mt-1 font-semibold">{orders}</p>
                </div>
                <div className="rounded-md bg-muted/40 p-3">
                  <p className="text-xs text-muted-foreground">Coupon actions</p>
                  <p className="mt-1 font-semibold">{couponActions}</p>
                </div>
                <div className="rounded-md bg-muted/40 p-3">
                  <p className="text-xs text-muted-foreground">Inventory reservations</p>
                  <p className="mt-1 font-semibold">
                    {reservationEvents ? stockReservations : "Not reported by runtime"}
                  </p>
                </div>
                <div className="rounded-md bg-muted/40 p-3">
                  <p className="text-xs text-muted-foreground">Returns processed</p>
                  <p className="mt-1 font-semibold">
                    {countActionEvents({ events, commandNames: ["request_return"], channel })}
                  </p>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </section>

      <Alert>
        <ShieldAlert className="mr-2 inline h-4 w-4" />
        <AlertTitle className="inline">Shared inventory</AlertTitle>
        <AlertDescription>
          Ecommerce and the physical store draw from the same UrbanStyle inventory pool. The
          dashboard reports only inventory-related events emitted by the simulation runtime.
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <div>
            <CardTitle>Real-time business event stream</CardTitle>
            <CardDescription>
              Backend events only. Showing the latest {Math.min(recentEvents.length, 60)} of up to{" "}
              {LIVE_EVENT_LIMIT} retained events; duplicate event records are collapsed by ID.
            </CardDescription>
          </div>
          <Badge variant={streamConnection === "connected" ? "success" : "outline"}>
            {connectionLabel(streamConnection)}
          </Badge>
        </CardHeader>
        <CardContent>
          {eventsQuery.error instanceof Error && events.length === 0 ? (
            <Alert variant="warning">
              <AlertTitle>Saved event history is unavailable</AlertTitle>
              <AlertDescription>{eventsQuery.error.message}</AlertDescription>
            </Alert>
          ) : eventsQuery.isLoading && events.length === 0 ? (
            <LoadingState label="Loading saved simulation events" />
          ) : recentEvents.length ? (
            <ol aria-live="polite" className="max-h-[440px] space-y-3 overflow-y-auto pr-1">
              {recentEvents.map((event) => {
                const shopper = eventShopper(event, shoppers);
                const failed = event.status.toLowerCase() === "failed";
                return (
                  <li key={event.id} className="rounded-lg border p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-sm font-medium">{eventDescription(event, shoppers)}</p>
                      <Badge variant={failed ? "destructive" : "outline"}>
                        {failed ? "Failed" : event.status}
                      </Badge>
                    </div>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {shopper?.customer_id ?? "Simulation"} ·{" "}
                      {event.channel_type.replace(/_/g, " ")} ·{" "}
                      {formatUtcTimestamp(event.created_at)}
                    </p>
                  </li>
                );
              })}
            </ol>
          ) : (
            <EmptyState
              title="No business events reported yet"
              description="Events will appear here only after the backend records shopper activity."
            />
          )}
        </CardContent>
      </Card>

      {!isTerminal ? (
        <Card>
          <CardHeader>
            <CardTitle>Simulation controls</CardTitle>
            <CardDescription>
              The current runtime supports cancellation. Pause and resume are not available.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-3">
            <Button
              variant="outline"
              disabled
              aria-describedby="unsupported-simulation-controls"
            >
              Pause
            </Button>
            <Button
              variant="outline"
              disabled
              aria-describedby="unsupported-simulation-controls"
            >
              Resume
            </Button>
            {confirmCancel ? (
              <div className="flex w-full flex-wrap items-center justify-between gap-3 rounded-md border border-destructive/40 bg-red-50 p-3">
                <p className="text-sm text-red-900">
                  Cancel this simulation? Active shopper journeys will stop.
                </p>
                <div className="flex gap-2">
                  <Button
                    variant="destructive"
                    disabled={cancelMutation.isPending}
                    onClick={() => cancelMutation.mutate()}
                  >
                    {cancelMutation.isPending ? (
                      <LoaderCircle className="h-4 w-4 animate-spin" />
                    ) : (
                      <XCircle className="h-4 w-4" />
                    )}
                    Confirm Cancel
                  </Button>
                  <Button
                    variant="outline"
                    disabled={cancelMutation.isPending}
                    onClick={() => setConfirmCancel(false)}
                  >
                    Keep Running
                  </Button>
                </div>
              </div>
            ) : (
              <Button variant="destructive" onClick={() => setConfirmCancel(true)}>
                <XCircle className="h-4 w-4" />
                Cancel Simulation
              </Button>
            )}
            <span id="unsupported-simulation-controls" className="sr-only">
              Pause and resume are not supported by the current simulation runtime.
            </span>
          </CardContent>
        </Card>
      ) : null}

      {isTerminal ? (
        <Card>
          <CardHeader>
            <CardTitle>Final simulation summary</CardTitle>
            <CardDescription>
              Results reflect the backend's completed execution and deterministic verification.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {resultsQuery.isLoading ? (
              <LoadingState label="Loading final simulation results" />
            ) : resultsQuery.error instanceof Error ? (
              <Alert variant="warning">
                <AlertTitle>Final report is unavailable</AlertTitle>
                <AlertDescription>{resultsQuery.error.message}</AlertDescription>
              </Alert>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MetricCard
                  label="Shoppers completed"
                  value={`${resultsQuery.data?.completed_shoppers ?? completedShopperCount} / ${resultsQuery.data?.total_shoppers ?? shoppers.length}`}
                />
                <MetricCard
                  label="Detected failures"
                  value={String(resultsQuery.data?.findings_count ?? findings.length)}
                />
                <MetricCard
                  label="Final verdict"
                  value={resultsQuery.data?.final_verdict ?? status.verdict ?? "Unavailable"}
                />
                <MetricCard
                  label="Estimated exposure"
                  value={
                    resultsQuery.data?.total_estimated_exposure_inr !== undefined
                      ? formatCurrency(resultsQuery.data.total_estimated_exposure_inr, "INR")
                      : "Unavailable"
                  }
                  detail="Estimate, not realized loss"
                />
              </div>
            )}
            {isCompleted ? (
              <Button
                onClick={() => {
                  const params = new URLSearchParams({ simulationId });
                  const compareTo = searchParams.get("compareTo");
                  if (compareTo) params.set("compareTo", compareTo);
                  navigate(`/findings?${params.toString()}`);
                }}
              >
                <ShieldAlert className="h-4 w-4" />
                View Findings
              </Button>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
