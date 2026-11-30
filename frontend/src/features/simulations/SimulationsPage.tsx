import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";

import { ApiError } from "@/api/client";
import { fetchChannels, fetchLocations } from "@/api/business";
import { fetchCampaigns, fetchConfigurations } from "@/api/configurations";
import { fetchSnapshots } from "@/api/integrations";
import { fetchPersonas } from "@/api/personas";
import { fetchScenarios } from "@/api/scenarios";
import {
  cancelSimulation,
  createSimulation,
  fetchSimulationDetail,
  fetchSimulations,
  pauseSimulation,
  resumeSimulation,
  startSimulation,
  subscribeSimulationStream,
} from "@/api/simulations";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import { DigitalTwinPage } from "@/features/digital-twin/DigitalTwinPage";

const ACTIVE_STATES = new Set(["validating", "queued", "running", "pausing", "cancelling"]);

export function SimulationsPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWrite = hasPermission("simulations:write");
  const canExecute = hasPermission("simulations:execute");

  const [viewMode, setViewMode] = useState<"orchestration" | "twin">("orchestration");
  const [name, setName] = useState("Q4 Pre-Launch Simulation");
  const [campaignVersionId, setCampaignVersionId] = useState("");
  const [snapshotId, setSnapshotId] = useState("");
  const [configVersionId, setConfigVersionId] = useState("");
  const [selectedChannels, setSelectedChannels] = useState<string[]>([]);
  const [selectedLocations, setSelectedLocations] = useState<string[]>([]);
  const [selectedPersonas, setSelectedPersonas] = useState<string[]>([]);
  const [selectedScenarios, setSelectedScenarios] = useState<string[]>([]);
  const [journeyCount, setJourneyCount] = useState(4);
  const [concurrencyLevel, setConcurrencyLevel] = useState(2);
  const [maxTotalSteps, setMaxTotalSteps] = useState(120);
  const [maxDurationSeconds, setMaxDurationSeconds] = useState(180);
  const [seed, setSeed] = useState(42);
  const [selectedRunId, setSelectedRunId] = useState("");

  const runsQuery = useQuery({
    queryKey: ["simulations", "list", activeTenant?.id],
    queryFn: fetchSimulations,
  });

  const campaignsQuery = useQuery({
    queryKey: ["campaigns", activeTenant?.id],
    queryFn: fetchCampaigns,
  });
  const snapshotsQuery = useQuery({
    queryKey: ["canonical", "snapshots", activeTenant?.id],
    queryFn: fetchSnapshots,
  });
  const configsQuery = useQuery({
    queryKey: ["configurations", activeTenant?.id],
    queryFn: fetchConfigurations,
  });
  const channelsQuery = useQuery({
    queryKey: ["channels", activeTenant?.id],
    queryFn: fetchChannels,
  });
  const locationsQuery = useQuery({
    queryKey: ["locations", activeTenant?.id],
    queryFn: fetchLocations,
  });
  const personasQuery = useQuery({
    queryKey: ["personas", "list", activeTenant?.id],
    queryFn: () => fetchPersonas(),
  });
  const scenariosQuery = useQuery({
    queryKey: ["scenarios", "list", activeTenant?.id],
    queryFn: () => fetchScenarios({ enabledOnly: true }),
  });

  const runs = runsQuery.data ?? [];
  const activeRunId = selectedRunId || runs[0]?.id || "";

  const detailQuery = useQuery({
    queryKey: ["simulations", "detail", activeRunId],
    queryFn: () => fetchSimulationDetail(activeRunId),
    enabled: Boolean(activeRunId),
    refetchInterval: (q) =>
      q.state.data && ACTIVE_STATES.has(q.state.data.status) ? 2000 : false,
  });

  useEffect(() => {
    const status = detailQuery.data?.status;
    if (!activeRunId || !status || !ACTIVE_STATES.has(status)) return;
    return subscribeSimulationStream(activeRunId, () => {
      void queryClient.invalidateQueries({ queryKey: ["simulations", "detail", activeRunId] });
      void queryClient.invalidateQueries({ queryKey: ["simulations", "list"] });
    });
  }, [activeRunId, detailQuery.data?.status, queryClient]);

  const invalidateSim = (runId?: string) => {
    void queryClient.invalidateQueries({ queryKey: ["simulations", "list"] });
    if (runId) {
      void queryClient.invalidateQueries({ queryKey: ["simulations", "detail", runId] });
    }
  };

  const createMutation = useMutation({
    mutationFn: createSimulation,
    onSuccess: (created) => {
      setSelectedRunId(created.id);
      invalidateSim(created.id);
    },
  });
  const startMutation = useMutation({
    mutationFn: startSimulation,
    onSuccess: (res) => invalidateSim(res.id),
  });
  const pauseMutation = useMutation({
    mutationFn: pauseSimulation,
    onSuccess: (res) => invalidateSim(res.id),
  });
  const resumeMutation = useMutation({
    mutationFn: resumeSimulation,
    onSuccess: (res) => invalidateSim(res.id),
  });
  const cancelMutation = useMutation({
    mutationFn: cancelSimulation,
    onSuccess: (res) => invalidateSim(res.id),
  });

  if (viewMode === "twin") {
    return (
      <div className="space-y-4">
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => setViewMode("orchestration")}>
            Back to Campaign Orchestration
          </Button>
        </div>
        <DigitalTwinPage />
      </div>
    );
  }

  if (runsQuery.isLoading) {
    return <LoadingState label="Loading simulation runs..." />;
  }
  if (runsQuery.isError) {
    return <ErrorState message="Failed to load simulation runs." />;
  }

  const publishedCampaigns = (campaignsQuery.data ?? []).filter((c) =>
    Boolean(c.active_published_version_id)
  );
  const snapshots = snapshotsQuery.data ?? [];
  const publishedConfigs = (configsQuery.data ?? []).filter((c) =>
    Boolean(c.active_published_version_id)
  );
  const channels = channelsQuery.data ?? [];
  const locations = locationsQuery.data ?? [];
  const personas = personasQuery.data ?? [];
  const scenarios = (scenariosQuery.data ?? []).filter(
    (s) => s.active_version?.status === "validated"
  );

  const effCampaignVer =
    campaignVersionId || (publishedCampaigns[0]?.active_published_version_id ?? "");
  const effSnapshot = snapshotId || (snapshots[0]?.id ?? "");
  const effConfigVer = configVersionId || (publishedConfigs[0]?.active_published_version_id ?? "");
  const effChannels =
    selectedChannels.length > 0 ? selectedChannels : channels.map((c) => c.code);
  const effLocations =
    selectedLocations.length > 0 ? selectedLocations : locations.map((l) => l.code);
  const effPersonas =
    selectedPersonas.length > 0 ? selectedPersonas : personas.slice(0, 1).map((p) => p.id);
  const effScenarios =
    selectedScenarios.length > 0 ? selectedScenarios : scenarios.slice(0, 1).map((s) => s.id);

  const handleLaunch = (e: FormEvent, autoStart: boolean) => {
    e.preventDefault();
    createMutation.mutate({
      name,
      campaign_version_id: effCampaignVer,
      snapshot_id: effSnapshot,
      business_configuration_version_id: effConfigVer,
      channel_codes: effChannels,
      location_codes: effLocations,
      persona_ids: effPersonas,
      scenario_ids: effScenarios,
      journey_count: journeyCount,
      concurrency_level: concurrencyLevel,
      max_total_steps: maxTotalSteps,
      max_duration_seconds: maxDurationSeconds,
      seed,
      auto_start: autoStart,
    });
  };

  const activeRun = detailQuery.data;
  const progressPct =
    activeRun && activeRun.total_journeys > 0
      ? Math.round(
          ((activeRun.completed_journeys + activeRun.failed_journeys) / activeRun.total_journeys) *
            100
        )
      : 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Simulation Orchestration & Live Monitoring
          </h1>
          <p className="text-sm text-muted-foreground">
            Validate campaign inputs, enqueue isolated Digital Twin simulations via Redis, and
            monitor real persisted progress and findings over SSE.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => setViewMode("twin")}>
          Open Digital Twin Inspector
        </Button>
      </div>

      {createMutation.isError ? (
        <Alert variant="destructive">
          <AlertDescription>
            {createMutation.error instanceof ApiError
              ? createMutation.error.message
              : "Failed to create simulation."}
          </AlertDescription>
        </Alert>
      ) : null}

      {canWrite ? (
        <Card>
          <CardHeader>
            <CardTitle>Campaign Simulation Setup</CardTitle>
            <CardDescription>
              Pin immutable campaign, snapshot, policy, channels, locations, personas, and
              scenarios before execution.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={(e) => handleLaunch(e, true)} className="space-y-4">
              <div className="grid gap-4 md:grid-cols-4">
                <div className="space-y-1.5">
                  <Label htmlFor="sim-name">Simulation Name</Label>
                  <Input
                    id="sim-name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    required
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sim-campaign">Published Campaign Version</Label>
                  <Select
                    id="sim-campaign"
                    value={effCampaignVer}
                    onChange={(e) => setCampaignVersionId(e.target.value)}
                  >
                    {publishedCampaigns.length === 0 ? (
                      <option value="">No published campaign</option>
                    ) : (
                      publishedCampaigns.map((c) => (
                        <option key={c.id} value={c.active_published_version_id!}>
                          {c.name}
                        </option>
                      ))
                    )}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sim-snapshot">Digital Twin Snapshot</Label>
                  <Select
                    id="sim-snapshot"
                    value={effSnapshot}
                    onChange={(e) => setSnapshotId(e.target.value)}
                  >
                    {snapshots.length === 0 ? (
                      <option value="">No snapshot</option>
                    ) : (
                      snapshots.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.status})
                        </option>
                      ))
                    )}
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="sim-policy">Published Policy Version</Label>
                  <Select
                    id="sim-policy"
                    value={effConfigVer}
                    onChange={(e) => setConfigVersionId(e.target.value)}
                  >
                    {publishedConfigs.length === 0 ? (
                      <option value="">No published policy</option>
                    ) : (
                      publishedConfigs.map((c) => (
                        <option key={c.id} value={c.active_published_version_id!}>
                          {c.name}
                        </option>
                      ))
                    )}
                  </Select>
                </div>
              </div>

              <div className="grid gap-4 md:grid-cols-5">
                <div className="space-y-1.5">
                  <Label>Journeys</Label>
                  <Input
                    type="number"
                    min={1}
                    max={50}
                    value={journeyCount}
                    onChange={(e) => setJourneyCount(Number(e.target.value) || 1)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Concurrency</Label>
                  <Input
                    type="number"
                    min={1}
                    max={20}
                    value={concurrencyLevel}
                    onChange={(e) => setConcurrencyLevel(Number(e.target.value) || 1)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Max Steps</Label>
                  <Input
                    type="number"
                    min={1}
                    max={500}
                    value={maxTotalSteps}
                    onChange={(e) => setMaxTotalSteps(Number(e.target.value) || 100)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Timeout (s)</Label>
                  <Input
                    type="number"
                    min={10}
                    max={600}
                    value={maxDurationSeconds}
                    onChange={(e) => setMaxDurationSeconds(Number(e.target.value) || 60)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Seed</Label>
                  <Input
                    type="number"
                    min={0}
                    value={seed}
                    onChange={(e) => setSeed(Number(e.target.value) || 0)}
                  />
                </div>
              </div>

              <div className="grid gap-4 text-xs md:grid-cols-2">
                <div className="space-y-1">
                  <span className="font-medium">
                    Channels ({effChannels.length}) & Locations ({effLocations.length})
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {channels.map((ch) => (
                      <label key={ch.id} className="flex items-center gap-1 rounded border px-2 py-1">
                        <input
                          type="checkbox"
                          checked={effChannels.includes(ch.code)}
                          onChange={(e) =>
                            setSelectedChannels(
                              e.target.checked
                                ? [...effChannels, ch.code]
                                : effChannels.filter((x) => x !== ch.code)
                            )
                          }
                        />
                        {ch.code}
                      </label>
                    ))}
                    {locations.map((loc) => (
                      <label
                        key={loc.id}
                        className="flex items-center gap-1 rounded border px-2 py-1"
                      >
                        <input
                          type="checkbox"
                          checked={effLocations.includes(loc.code)}
                          onChange={(e) =>
                            setSelectedLocations(
                              e.target.checked
                                ? [...effLocations, loc.code]
                                : effLocations.filter((x) => x !== loc.code)
                            )
                          }
                        />
                        {loc.code}
                      </label>
                    ))}
                  </div>
                </div>
                <div className="space-y-1">
                  <span className="font-medium">
                    Personas ({effPersonas.length}) & Validated Scenarios ({effScenarios.length})
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {personas.map((p) => (
                      <label key={p.id} className="flex items-center gap-1 rounded border px-2 py-1">
                        <input
                          type="checkbox"
                          checked={effPersonas.includes(p.id)}
                          onChange={(e) =>
                            setSelectedPersonas(
                              e.target.checked
                                ? [...effPersonas, p.id]
                                : effPersonas.filter((x) => x !== p.id)
                            )
                          }
                        />
                        {p.name}
                      </label>
                    ))}
                    {scenarios.map((sc) => (
                      <label
                        key={sc.id}
                        className="flex items-center gap-1 rounded border px-2 py-1"
                      >
                        <input
                          type="checkbox"
                          checked={effScenarios.includes(sc.id)}
                          onChange={(e) =>
                            setSelectedScenarios(
                              e.target.checked
                                ? [...effScenarios, sc.id]
                                : effScenarios.filter((x) => x !== sc.id)
                            )
                          }
                        />
                        {sc.name}
                      </label>
                    ))}
                  </div>
                </div>
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  type="submit"
                  disabled={
                    !effCampaignVer ||
                    !effSnapshot ||
                    !effConfigVer ||
                    effScenarios.length === 0 ||
                    createMutation.isPending
                  }
                >
                  Validate & Queue Simulation
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={
                    !effCampaignVer ||
                    !effSnapshot ||
                    !effConfigVer ||
                    effScenarios.length === 0 ||
                    createMutation.isPending
                  }
                  onClick={(e) => handleLaunch(e, false)}
                >
                  Save Draft
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {runs.length === 0 ? (
        <EmptyState
          title="No simulations created yet"
          description="Configure a campaign simulation above and queue it for background execution."
        />
      ) : activeRun ? (
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle>{activeRun.configuration.name}</CardTitle>
                <CardDescription className="font-mono text-xs">
                  Run {activeRun.id} · Seed {activeRun.seed} · Concurrency{" "}
                  {activeRun.concurrency_level} · Retries {activeRun.retry_count}/
                  {activeRun.max_retries}
                </CardDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Select
                  aria-label="Select Simulation Run"
                  className="w-56"
                  value={activeRun.id}
                  onChange={(e) => setSelectedRunId(e.target.value)}
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.status.toUpperCase()} — {r.id.slice(0, 8)}
                    </option>
                  ))}
                </Select>
                <Badge
                  variant={
                    activeRun.status === "completed"
                      ? "success"
                      : activeRun.status === "failed" || activeRun.status === "cancelled"
                        ? "destructive"
                        : "default"
                  }
                >
                  {activeRun.status}
                </Badge>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <div>
              <div className="mb-1 flex justify-between text-xs">
                <span>Execution Progress</span>
                <span>
                  {progressPct}% ({activeRun.completed_journeys + activeRun.failed_journeys}/
                  {activeRun.total_journeys} journeys)
                </span>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full bg-primary transition-all"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>

            {canExecute ? (
              <div className="flex flex-wrap gap-2">
                {activeRun.status === "draft" ? (
                  <Button size="sm" onClick={() => startMutation.mutate(activeRun.id)}>
                    Start Run
                  </Button>
                ) : null}
                {activeRun.status === "queued" || activeRun.status === "running" ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => pauseMutation.mutate(activeRun.id)}
                  >
                    Pause
                  </Button>
                ) : null}
                {activeRun.status === "paused" ? (
                  <Button size="sm" onClick={() => resumeMutation.mutate(activeRun.id)}>
                    Resume
                  </Button>
                ) : null}
                {activeRun.status !== "completed" &&
                activeRun.status !== "failed" &&
                activeRun.status !== "cancelled" ? (
                  <Button
                    size="sm"
                    variant="destructive"
                    onClick={() => cancelMutation.mutate(activeRun.id)}
                  >
                    Cancel
                  </Button>
                ) : null}
              </div>
            ) : null}

            {activeRun.last_error ? (
              <Alert variant="destructive">
                <AlertDescription>Worker Error: {activeRun.last_error}</AlertDescription>
              </Alert>
            ) : null}

            <div className="grid gap-3 text-xs sm:grid-cols-3 lg:grid-cols-6">
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Active Journeys</p>
                <p className="text-base font-bold">{activeRun.active_journeys}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Completed / Failed</p>
                <p className="text-base font-bold">
                  {activeRun.completed_journeys} / {activeRun.failed_journeys}
                </p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Transactions</p>
                <p className="text-base font-bold">{activeRun.transaction_count}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Invariants Passed</p>
                <p className="text-base font-bold">{activeRun.invariant_passed_count}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Invariants Failed</p>
                <p className="text-base font-bold">{activeRun.invariant_failed_count}</p>
              </div>
              <div className="rounded border p-2.5">
                <p className="text-muted-foreground">Findings by Severity</p>
                <p className="font-mono text-[11px]">
                  {Object.keys(activeRun.findings_by_severity).length === 0
                    ? "None"
                    : Object.entries(activeRun.findings_by_severity)
                        .map(([k, v]) => `${k}:${v}`)
                        .join(" ")}
                </p>
              </div>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold">
                Event Timeline ({activeRun.events.length})
              </h3>
              <div className="divide-y rounded-md border text-xs">
                {activeRun.events.map((ev) => (
                  <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 p-2.5">
                    <div>
                      <span className="font-mono font-semibold">{ev.event_type}</span> — {ev.message}
                    </div>
                    <Badge variant="outline">{ev.status}</Badge>
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
