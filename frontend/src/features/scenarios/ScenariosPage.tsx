import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { ApiError } from "@/api/client";
import { fetchSnapshots } from "@/api/integrations";
import {
  createScenarioFromTemplate,
  fetchScenarios,
  fetchScenarioTemplates,
  generateScenarios,
  toggleScenarioEnabled,
  updateScenario,
  validateScenario,
} from "@/api/scenarios";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { ScenarioCategory, ScenarioPayload, ScenarioRecord } from "@/types/api";

export function ScenariosPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWrite = hasPermission("scenarios:write");
  const canGenerate = hasPermission("scenarios:generate");

  const [selectedCategories, setSelectedCategories] = useState<ScenarioCategory[]>([
    "promotion_discount_stacking",
    "concurrent_inventory_race",
    "duplicate_refund",
  ]);
  const [count, setCount] = useState(3);
  const [mode, setMode] = useState<"deterministic_fixture" | "ai_claude">(
    "deterministic_fixture"
  );
  const [seed, setSeed] = useState(42);
  const [selectedSnapshotId, setSelectedSnapshotId] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [editingScenario, setEditingScenario] = useState<ScenarioRecord | null>(null);
  const [editDraft, setEditDraft] = useState<ScenarioPayload | null>(null);
  const [expandedScenarioId, setExpandedScenarioId] = useState<string>("");

  const templatesQuery = useQuery({
    queryKey: ["scenarios", "templates"],
    queryFn: fetchScenarioTemplates,
  });

  const scenariosQuery = useQuery({
    queryKey: ["scenarios", "list", activeTenant?.id, categoryFilter],
    queryFn: () => fetchScenarios({ category: categoryFilter || undefined }),
  });

  const snapshotsQuery = useQuery({
    queryKey: ["canonical", "snapshots", activeTenant?.id],
    queryFn: fetchSnapshots,
  });

  const generateMutation = useMutation({
    mutationFn: generateScenarios,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scenarios", "list"] });
    },
  });

  const createFromTemplateMutation = useMutation({
    mutationFn: ({ tpl, snapshotId }: { tpl: ScenarioPayload; snapshotId?: string }) =>
      createScenarioFromTemplate(tpl, snapshotId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scenarios", "list"] });
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: ScenarioPayload }) =>
      updateScenario(id, payload),
    onSuccess: () => {
      setEditingScenario(null);
      setEditDraft(null);
      void queryClient.invalidateQueries({ queryKey: ["scenarios", "list"] });
    },
  });

  const validateMutation = useMutation({
    mutationFn: ({ id, snapshotId }: { id: string; snapshotId?: string }) =>
      validateScenario(id, {
        snapshotId: snapshotId || null,
        requireSnapshotData: Boolean(snapshotId),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scenarios", "list"] });
    },
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) =>
      toggleScenarioEnabled(id, enabled),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["scenarios", "list"] });
    },
  });

  if (templatesQuery.isLoading || scenariosQuery.isLoading) {
    return <LoadingState label="Loading Scenario Engine" />;
  }

  const loadError = templatesQuery.error ?? scenariosQuery.error;
  if (loadError) {
    return (
      <ErrorState
        title="Unable to load scenarios"
        message={loadError instanceof Error ? loadError.message : "Failed to load scenarios."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => void scenariosQuery.refetch()}
      />
    );
  }

  const templates = templatesQuery.data ?? [];
  const scenarios = scenariosQuery.data ?? [];
  const snapshots = snapshotsQuery.data ?? [];

  const toggleCategory = (cat: ScenarioCategory) => {
    setSelectedCategories((prev) =>
      prev.includes(cat) ? prev.filter((item) => item !== cat) : [...prev, cat]
    );
  };

  const handleSaveEdit = (e: FormEvent) => {
    e.preventDefault();
    if (!editingScenario || !editDraft) return;
    updateMutation.mutate({ id: editingScenario.id, payload: editDraft });
  };

  const actionError =
    generateMutation.error ??
    createFromTemplateMutation.error ??
    updateMutation.error ??
    validateMutation.error ??
    toggleMutation.error;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Scenario Engine & Validation</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Build, validate, and manage executable omnichannel test journeys across all 7 coverage
          domains.
        </p>
      </div>

      {actionError ? (
        <ErrorState
          title="Scenario action failed"
          message={actionError instanceof Error ? actionError.message : "Validation failed."}
          correlationId={actionError instanceof ApiError ? actionError.correlationId : null}
        />
      ) : null}

      {canGenerate ? (
        <Card>
          <CardHeader>
            <CardTitle>Generate Validated Scenarios</CardTitle>
            <CardDescription>
              Every proposed scenario runs through the 6-gate validation pipeline before saving.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="sc-mode">Generator Mode</Label>
                <Select
                  id="sc-mode"
                  value={mode}
                  onChange={(e) =>
                    setMode(e.target.value as "deterministic_fixture" | "ai_claude")
                  }
                >
                  <option value="deterministic_fixture">Deterministic Fixture (Offline)</option>
                  <option value="ai_claude">Claude AI Provider</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sc-count">Count (1–7)</Label>
                <Input
                  id="sc-count"
                  type="number"
                  min={1}
                  max={7}
                  value={count}
                  onChange={(e) => setCount(Math.max(1, Math.min(7, Number(e.target.value) || 1)))}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sc-seed">Seed</Label>
                <Input
                  id="sc-seed"
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value) || 0)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="sc-snapshot">Validate Against Snapshot (Optional)</Label>
                <Select
                  id="sc-snapshot"
                  value={selectedSnapshotId}
                  onChange={(e) => setSelectedSnapshotId(e.target.value)}
                >
                  <option value="">Structural validation only</option>
                  {snapshots.map((snap) => (
                    <option key={snap.id} value={snap.id}>
                      {snap.name} ({snap.status})
                    </option>
                  ))}
                </Select>
              </div>
            </div>

            <div className="grid gap-2 md:grid-cols-2">
              {templates.map((tpl) => {
                const checked = selectedCategories.includes(tpl.category);
                return (
                  <label
                    key={tpl.category}
                    className={`flex cursor-pointer items-start gap-2 rounded-md border p-2.5 text-xs ${
                      checked ? "border-primary bg-primary/5" : ""
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleCategory(tpl.category)}
                      className="mt-0.5"
                    />
                    <div className="flex-1">
                      <p className="font-mono font-semibold">{tpl.category}</p>
                      <p className="text-muted-foreground">{tpl.description}</p>
                    </div>
                    {canWrite ? (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={(ev) => {
                          ev.preventDefault();
                          createFromTemplateMutation.mutate({
                            tpl: tpl.template,
                            snapshotId: selectedSnapshotId || undefined,
                          });
                        }}
                      >
                        Use Template
                      </Button>
                    ) : null}
                  </label>
                );
              })}
            </div>

            <Button
              type="button"
              disabled={selectedCategories.length === 0 || generateMutation.isPending}
              onClick={() =>
                generateMutation.mutate({
                  categories: selectedCategories,
                  count,
                  mode,
                  seed,
                  snapshot_id: selectedSnapshotId || null,
                  save_to_library: true,
                })
              }
            >
              {generateMutation.isPending ? "Generating & Validating..." : "Generate Scenarios"}
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {editingScenario && editDraft ? (
        <Card>
          <CardHeader>
            <CardTitle>Edit Scenario — {editingScenario.name}</CardTitle>
            <CardDescription>
              Updates run through all 6 validation gates and create a new scenario version.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveEdit} className="space-y-4">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Name</Label>
                  <Input
                    required
                    value={editDraft.name}
                    onChange={(e) => setEditDraft({ ...editDraft, name: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Max Duration (Seconds)</Label>
                  <Input
                    type="number"
                    min={1}
                    max={300}
                    value={editDraft.limits.max_duration_seconds}
                    onChange={(e) =>
                      setEditDraft({
                        ...editDraft,
                        limits: {
                          ...editDraft.limits,
                          max_duration_seconds: Number(e.target.value) || 60,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-1.5 md:col-span-2">
                  <Label>Description</Label>
                  <Input
                    required
                    value={editDraft.description}
                    onChange={(e) => setEditDraft({ ...editDraft, description: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={updateMutation.isPending}>
                  Save Validated Version
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setEditingScenario(null);
                    setEditDraft(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Scenario Library ({scenarios.length})</CardTitle>
              <CardDescription>
                Reusable journeys ready for Phase 7 Digital Twin execution.
              </CardDescription>
            </div>
            <Select
              aria-label="Filter Scenarios by Category"
              className="w-64"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">All Categories</option>
              {templates.map((t) => (
                <option key={t.category} value={t.category}>
                  {t.category}
                </option>
              ))}
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          {scenarios.length === 0 ? (
            <EmptyState
              title="No scenarios saved"
              description="Use a curated template or generate scenarios above."
            />
          ) : (
            <div className="divide-y rounded-md border">
              {scenarios.map((sc) => {
                const ver = sc.active_version;
                const expanded = expandedScenarioId === sc.id;
                return (
                  <div key={sc.id} className="space-y-3 p-4 text-sm">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold">{sc.name}</span>
                          <Badge variant="outline">{sc.category}</Badge>
                          <Badge variant={ver?.status === "validated" ? "success" : "destructive"}>
                            {ver?.status ?? "unknown"}
                          </Badge>
                          <Badge variant={sc.is_enabled ? "default" : "secondary"}>
                            {sc.is_enabled ? "Enabled" : "Disabled"}
                          </Badge>
                        </div>
                        {ver ? (
                          <p className="text-xs text-muted-foreground">
                            {ver.scenario_payload.description}
                          </p>
                        ) : null}
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setExpandedScenarioId(expanded ? "" : sc.id)}
                        >
                          {expanded ? "Hide Validation" : "6-Gate Report"}
                        </Button>
                        {canWrite ? (
                          <>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                validateMutation.mutate({
                                  id: sc.id,
                                  snapshotId: selectedSnapshotId || undefined,
                                })
                              }
                            >
                              Re-Validate
                            </Button>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() =>
                                toggleMutation.mutate({ id: sc.id, enabled: !sc.is_enabled })
                              }
                            >
                              {sc.is_enabled ? "Disable" : "Enable"}
                            </Button>
                            {ver ? (
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => {
                                  setEditingScenario(sc);
                                  setEditDraft(ver.scenario_payload);
                                }}
                              >
                                Edit
                              </Button>
                            ) : null}
                          </>
                        ) : null}
                      </div>
                    </div>

                    {expanded && ver ? (
                      <div className="grid gap-2 rounded-md bg-muted/30 p-3 text-xs md:grid-cols-2">
                        {ver.validation_report.gates.map((gate) => (
                          <div key={gate.gate} className="rounded border bg-background p-2">
                            <div className="flex items-center justify-between">
                              <span className="font-mono font-semibold">{gate.gate}</span>
                              <Badge variant={gate.passed ? "success" : "destructive"}>
                                {gate.passed ? "PASS" : "FAIL"}
                              </Badge>
                            </div>
                            <p className="mt-1 text-muted-foreground">{gate.messages.join(" ")}</p>
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
