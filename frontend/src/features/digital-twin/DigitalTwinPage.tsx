import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { fetchConfigurations } from "@/api/configurations";
import {
  createDigitalTwin,
  executeTwinScenario,
  fetchDigitalTwins,
  fetchTwinAuditDetail,
  fetchTwinAudits,
  fetchTwinInventory,
  fetchTwinOrders,
  fetchTwinTraces,
  resetDigitalTwin,
  runTwinInvariantAudit,
} from "@/api/digitalTwin";
import { fetchSnapshots } from "@/api/integrations";
import { fetchScenarios } from "@/api/scenarios";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { AuditRunDetail, ExecuteScenarioResponse } from "@/types/api";

export function DigitalTwinPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWrite = hasPermission("simulations:write");
  const canExecute = hasPermission("simulations:execute");

  const [twinName, setTwinName] = useState("Pre-Launch Twin");
  const [snapshotId, setSnapshotId] = useState("");
  const [configVersionId, setConfigVersionId] = useState("");
  const [seed, setSeed] = useState(42);
  const [selectedTwinId, setSelectedTwinId] = useState("");
  const [selectedScenarioId, setSelectedScenarioId] = useState("");
  const [lastSummary, setLastSummary] = useState<ExecuteScenarioResponse | null>(null);
  const [latestAudit, setLatestAudit] = useState<AuditRunDetail | null>(null);

  const twinsQuery = useQuery({
    queryKey: ["digital-twins", activeTenant?.id],
    queryFn: fetchDigitalTwins,
  });
  const snapshotsQuery = useQuery({
    queryKey: ["canonical", "snapshots", activeTenant?.id],
    queryFn: fetchSnapshots,
  });
  const configsQuery = useQuery({
    queryKey: ["configurations", activeTenant?.id],
    queryFn: fetchConfigurations,
  });
  const scenariosQuery = useQuery({
    queryKey: ["scenarios", "list", activeTenant?.id],
    queryFn: () => fetchScenarios({ enabledOnly: true }),
  });

  const twins = twinsQuery.data ?? [];
  const activeTwin = twins.find((t) => t.id === selectedTwinId) ?? twins[0] ?? null;

  const inventoryQuery = useQuery({
    queryKey: ["digital-twins", activeTwin?.id, "inventory"],
    queryFn: () => fetchTwinInventory(activeTwin!.id),
    enabled: Boolean(activeTwin),
  });
  const ordersQuery = useQuery({
    queryKey: ["digital-twins", activeTwin?.id, "orders"],
    queryFn: () => fetchTwinOrders(activeTwin!.id),
    enabled: Boolean(activeTwin),
  });
  const tracesQuery = useQuery({
    queryKey: ["digital-twins", activeTwin?.id, "traces"],
    queryFn: () => fetchTwinTraces(activeTwin!.id),
    enabled: Boolean(activeTwin),
  });
  const auditsQuery = useQuery({
    queryKey: ["digital-twins", activeTwin?.id, "audits"],
    queryFn: async () => {
      const runs = await fetchTwinAudits(activeTwin!.id);
      if (runs.length === 0) return null;
      return fetchTwinAuditDetail(activeTwin!.id, runs[0].id);
    },
    enabled: Boolean(activeTwin),
  });

  const auditMutation = useMutation({
    mutationFn: runTwinInvariantAudit,
    onSuccess: (res) => {
      setLatestAudit(res);
      void queryClient.invalidateQueries({ queryKey: ["digital-twins", res.twin_id, "audits"] });
    },
  });

  const invalidateTwin = (id?: string) => {
    void queryClient.invalidateQueries({ queryKey: ["digital-twins"] });
    if (id) {
      void queryClient.invalidateQueries({ queryKey: ["digital-twins", id] });
    }
  };

  const createMutation = useMutation({
    mutationFn: createDigitalTwin,
    onSuccess: (created) => {
      setSelectedTwinId(created.id);
      invalidateTwin(created.id);
    },
  });

  const resetMutation = useMutation({
    mutationFn: resetDigitalTwin,
    onSuccess: (ws) => {
      setLastSummary(null);
      invalidateTwin(ws.id);
    },
  });

  const executeScenarioMutation = useMutation({
    mutationFn: ({ twinId, scenarioId }: { twinId: string; scenarioId: string }) =>
      executeTwinScenario(twinId, { scenario_id: scenarioId, reset_before_run: false }),
    onSuccess: (res) => {
      setLastSummary(res);
      invalidateTwin(res.twin_id);
    },
  });

  if (twinsQuery.isLoading) {
    return <LoadingState label="Loading isolated Digital Twins..." />;
  }
  if (twinsQuery.isError) {
    return <ErrorState message="Failed to load Digital Twin workspaces." />;
  }

  const snapshots = snapshotsQuery.data ?? [];
  const publishedVersions = (configsQuery.data ?? [])
    .filter((cfg) => Boolean(cfg.active_published_version_id))
    .map((cfg) => ({
      id: cfg.active_published_version_id as string,
      label: `${cfg.name} (active published)`,
    }));
  const scenarios = (scenariosQuery.data ?? []).filter(
    (sc) => sc.active_version?.status === "validated"
  );

  const effectiveSnapshotId = snapshotId || snapshots[0]?.id || "";
  const effectiveConfigId = configVersionId || publishedVersions[0]?.id || "";
  const effectiveScenarioId = selectedScenarioId || scenarios[0]?.id || "";

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    if (!effectiveSnapshotId || !effectiveConfigId) return;
    createMutation.mutate({
      name: twinName,
      snapshot_id: effectiveSnapshotId,
      business_configuration_version_id: effectiveConfigId,
      seed,
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Digital Twin & Transaction Sandbox
          </h1>
          <p className="text-sm text-muted-foreground">
            Isolated retail Digital Twin workspaces hydrated from immutable snapshots and
            published policies. Campaign-wide orchestration and invariant scoring arrive in Phase 8.
          </p>
        </div>
        <Badge variant="outline">Simulation-Only Writes</Badge>
      </div>

      {canWrite ? (
        <Card>
          <CardHeader>
            <CardTitle>Create Isolated Digital Twin</CardTitle>
            <CardDescription>
              Clones normalized catalog, inventory, prices, promotions, coupons, and loyalty state
              into an isolated sandbox.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreate} className="grid gap-4 md:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="twin-name">Workspace Name</Label>
                <Input
                  id="twin-name"
                  value={twinName}
                  onChange={(e) => setTwinName(e.target.value)}
                  required
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="twin-snapshot">Immutable Snapshot</Label>
                <Select
                  id="twin-snapshot"
                  value={effectiveSnapshotId}
                  onChange={(e) => setSnapshotId(e.target.value)}
                >
                  {snapshots.length === 0 ? (
                    <option value="">No snapshots available</option>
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
                <Label htmlFor="twin-config">Published Policy Version</Label>
                <Select
                  id="twin-config"
                  value={effectiveConfigId}
                  onChange={(e) => setConfigVersionId(e.target.value)}
                >
                  {publishedVersions.length === 0 ? (
                    <option value="">No published policy</option>
                  ) : (
                    publishedVersions.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.label}
                      </option>
                    ))
                  )}
                </Select>
              </div>
              <div className="flex items-end gap-2">
                <div className="w-24 space-y-1.5">
                  <Label htmlFor="twin-seed">Seed</Label>
                  <Input
                    id="twin-seed"
                    type="number"
                    min={0}
                    value={seed}
                    onChange={(e) => setSeed(Number(e.target.value) || 0)}
                  />
                </div>
                <Button
                  type="submit"
                  disabled={!effectiveSnapshotId || !effectiveConfigId || createMutation.isPending}
                >
                  Hydrate Twin
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {twins.length === 0 ? (
        <EmptyState
          title="No Digital Twins hydrated yet"
          description="Create an isolated Digital Twin above from a ready snapshot and published configuration."
        />
      ) : activeTwin ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <CardTitle>{activeTwin.name}</CardTitle>
                  <CardDescription className="font-mono text-xs">
                    Baseline: {activeTwin.baseline_hash.slice(0, 16)} · State:{" "}
                    {(activeTwin.current_state_hash ?? "").slice(0, 16)} · Seed: {activeTwin.seed}
                  </CardDescription>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Select
                    aria-label="Select Digital Twin"
                    className="w-56"
                    value={activeTwin.id}
                    onChange={(e) => setSelectedTwinId(e.target.value)}
                  >
                    {twins.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </Select>
                  {canWrite ? (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={resetMutation.isPending}
                      onClick={() => resetMutation.mutate(activeTwin.id)}
                    >
                      Reset to Baseline
                    </Button>
                  ) : null}
                </div>
              </div>
            </CardHeader>
            {canExecute ? (
              <CardContent className="flex flex-wrap items-end gap-3 border-t pt-4">
                <div className="min-w-[260px] flex-1 space-y-1.5">
                  <Label htmlFor="exec-scenario">Validated Scenario</Label>
                  <Select
                    id="exec-scenario"
                    value={effectiveScenarioId}
                    onChange={(e) => setSelectedScenarioId(e.target.value)}
                  >
                    {scenarios.length === 0 ? (
                      <option value="">No enabled validated scenarios</option>
                    ) : (
                      scenarios.map((sc) => (
                        <option key={sc.id} value={sc.id}>
                          {sc.name} ({sc.category})
                        </option>
                      ))
                    )}
                  </Select>
                </div>
                <Button
                  disabled={!effectiveScenarioId || executeScenarioMutation.isPending}
                  onClick={() =>
                    executeScenarioMutation.mutate({
                      twinId: activeTwin.id,
                      scenarioId: effectiveScenarioId,
                    })
                  }
                >
                  {executeScenarioMutation.isPending ? "Executing..." : "Run Scenario Actors"}
                </Button>
                <Button
                  variant="secondary"
                  disabled={auditMutation.isPending}
                  onClick={() => auditMutation.mutate(activeTwin.id)}
                >
                  {auditMutation.isPending ? "Auditing..." : "Run Invariant Audit"}
                </Button>
              </CardContent>
            ) : null}
          </Card>

          {(latestAudit ?? auditsQuery.data) ? (
            (() => {
              const audit = latestAudit ?? auditsQuery.data!;
              return (
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <CardTitle>Deterministic Invariant Audit ({audit.total_invariants})</CardTitle>
                        <CardDescription className="font-mono text-xs">
                          Policy {audit.policy_version_label} · Passed: {audit.passed_count} ·
                          Failed: {audit.failed_count} · Unverified: {audit.unverified_count} · N/A:{" "}
                          {audit.not_applicable_count}
                        </CardDescription>
                      </div>
                      <Badge
                        variant={
                          audit.overall_status === "PASS"
                            ? "success"
                            : audit.overall_status === "UNVERIFIED"
                              ? "warning"
                              : "destructive"
                        }
                      >
                        {audit.overall_status}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-4">
                    <div className="grid gap-2 text-xs md:grid-cols-2 lg:grid-cols-3">
                      {audit.invariant_results.map((inv) => (
                        <div key={inv.id} className="rounded border p-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-semibold">{inv.invariant_id}</span>
                            <Badge
                              variant={
                                inv.status === "PASS"
                                  ? "success"
                                  : inv.status === "FAIL" || inv.status === "ERROR"
                                    ? "destructive"
                                    : inv.status === "UNVERIFIED"
                                      ? "warning"
                                      : "secondary"
                              }
                            >
                              {inv.status}
                            </Badge>
                          </div>
                          <p className="mt-1 text-muted-foreground">{inv.actual}</p>
                        </div>
                      ))}
                    </div>

                    {audit.findings.length > 0 ? (
                      <div className="space-y-2">
                        <h3 className="text-sm font-semibold">
                          Emitted Findings ({audit.findings.length})
                        </h3>
                        {audit.findings.map((f) => (
                          <div
                            key={f.id}
                            className="space-y-1 rounded-md border border-destructive/40 bg-destructive/5 p-3 text-xs"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold">{f.title}</span>
                              <Badge variant="destructive">{f.severity}</Badge>
                            </div>
                            <p>
                              <strong>Expected:</strong> {f.expected_result}
                            </p>
                            <p>
                              <strong>Actual:</strong> {f.actual_result}
                            </p>
                            <p className="font-mono text-[11px] text-muted-foreground">
                              Traces: {f.evidence_trace_ids.length} · Config:{" "}
                              {f.business_configuration_version_id} · Snapshot: {f.snapshot_id}
                            </p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              );
            })()
          ) : null}

          {lastSummary ? (
            <Card>
              <CardHeader>
                <CardTitle>Last Execution — {lastSummary.scenario_name}</CardTitle>
                <CardDescription className="font-mono text-xs">
                  Run {lastSummary.run_id} · Succeeded: {lastSummary.succeeded_commands} · Rejected:{" "}
                  {lastSummary.rejected_commands} · State Hash:{" "}
                  {lastSummary.final_state_hash.slice(0, 16)}
                </CardDescription>
              </CardHeader>
            </Card>
          ) : null}

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Twin Inventory ({inventoryQuery.data?.length ?? 0})</CardTitle>
              </CardHeader>
              <CardContent>
                {(inventoryQuery.data ?? []).length === 0 ? (
                  <p className="text-sm text-muted-foreground">No inventory records in twin.</p>
                ) : (
                  <div className="divide-y rounded-md border text-xs">
                    {(inventoryQuery.data ?? []).map((inv) => (
                      <div key={inv.id} className="flex items-center justify-between p-2.5">
                        <span className="font-mono font-semibold">
                          {inv.sku} @ {inv.location_code}
                        </span>
                        <span>
                          On Hand: <strong>{inv.on_hand}</strong> · Reserved: {inv.reserved} · v
                          {inv.version}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Twin Orders ({ordersQuery.data?.length ?? 0})</CardTitle>
              </CardHeader>
              <CardContent>
                {(ordersQuery.data ?? []).length === 0 ? (
                  <p className="text-sm text-muted-foreground">No orders placed yet.</p>
                ) : (
                  <div className="divide-y rounded-md border text-xs">
                    {(ordersQuery.data ?? []).map((ord) => (
                      <div key={ord.id} className="flex items-center justify-between p-2.5">
                        <div>
                          <span className="font-semibold">{ord.actor_key}</span> ({ord.channel_code})
                        </div>
                        <div className="flex items-center gap-2">
                          <span>
                            {ord.currency} {ord.total}
                          </span>
                          <Badge variant="outline">{ord.status}</Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Transaction & Event Traces ({tracesQuery.data?.length ?? 0})</CardTitle>
              <CardDescription>
                Every command execution records before/after state, error codes, and correlation IDs.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {(tracesQuery.data ?? []).length === 0 ? (
                <p className="text-sm text-muted-foreground">No trace events recorded yet.</p>
              ) : (
                <div className="divide-y rounded-md border text-xs">
                  {(tracesQuery.data ?? []).map((tr) => (
                    <div key={tr.id} className="flex flex-wrap items-center justify-between gap-2 p-2.5">
                      <div>
                        <span className="font-mono font-semibold">{tr.command_name}</span> ·{" "}
                        {tr.actor_key} ({tr.channel_code})
                        {tr.error_code ? (
                          <span className="ml-2 text-destructive">[{tr.error_code}]</span>
                        ) : null}
                      </div>
                      <Badge
                        variant={
                          tr.result_status === "success"
                            ? "success"
                            : tr.result_status === "idempotent_replay"
                              ? "secondary"
                              : "destructive"
                        }
                      >
                        {tr.result_status}
                      </Badge>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
