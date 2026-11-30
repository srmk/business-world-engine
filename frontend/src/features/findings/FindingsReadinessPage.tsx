import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError } from "@/api/client";
import {
  evaluateReadiness,
  explainFinding,
  fetchFindingDetail,
  fetchFindings,
  fetchReadinessAssessments,
  retestFinding,
  updateFindingStatus,
} from "@/api/findingsReadiness";
import { fetchSimulations } from "@/api/simulations";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";

export function FindingsReadinessPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWriteFinding = hasPermission("findings:write");
  const canEvaluate = hasPermission("readiness:evaluate");

  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [skuFilter, setSkuFilter] = useState("");
  const [selectedFindingId, setSelectedFindingId] = useState("");
  const [selectedRunId, setSelectedRunId] = useState("");

  const findingsQuery = useQuery({
    queryKey: ["findings", "list", activeTenant?.id, severityFilter, statusFilter, skuFilter],
    queryFn: () =>
      fetchFindings({
        severity: severityFilter || undefined,
        status: statusFilter || undefined,
        sku: skuFilter || undefined,
      }),
  });

  const runsQuery = useQuery({
    queryKey: ["simulations", "list", activeTenant?.id],
    queryFn: fetchSimulations,
  });

  const assessmentsQuery = useQuery({
    queryKey: ["readiness", "list", activeTenant?.id],
    queryFn: fetchReadinessAssessments,
  });

  const findings = findingsQuery.data ?? [];
  const activeFindingId = selectedFindingId || findings[0]?.id || "";

  const detailQuery = useQuery({
    queryKey: ["findings", "detail", activeFindingId],
    queryFn: () => fetchFindingDetail(activeFindingId),
    enabled: Boolean(activeFindingId),
  });

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ["findings"] });
    void queryClient.invalidateQueries({ queryKey: ["readiness"] });
  };

  const evaluateMutation = useMutation({
    mutationFn: evaluateReadiness,
    onSuccess: invalidateAll,
  });
  const explainMutation = useMutation({
    mutationFn: ({ id }: { id: string }) => explainFinding(id, "deterministic_fixture"),
    onSuccess: invalidateAll,
  });
  const retestMutation = useMutation({
    mutationFn: ({ id }: { id: string }) => retestFinding(id, { resolve_on_pass: true }),
    onSuccess: invalidateAll,
  });
  const statusMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: "acknowledged" | "resolved" }) =>
      updateFindingStatus(id, { status, note: `Marked ${status} from Findings Console.` }),
    onSuccess: invalidateAll,
  });

  if (findingsQuery.isLoading || assessmentsQuery.isLoading) {
    return <LoadingState label="Loading findings and launch readiness..." />;
  }
  if (findingsQuery.isError || assessmentsQuery.isError) {
    return <ErrorState message="Failed to load findings or readiness assessments." />;
  }

  const runs = runsQuery.data ?? [];
  const effectiveRunId = selectedRunId || runs[0]?.id || "";
  const latestAssessment = assessmentsQuery.data?.[0] ?? null;
  const activeDetail = detailQuery.data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Findings & Launch Readiness Gate</h1>
          <p className="text-sm text-muted-foreground">
            Deterministic launch readiness decisions, evidence chains, estimated exposure, AI
            root-cause notes, and isolated retesting.
          </p>
        </div>
        <Badge variant="outline">Deterministic Gate (No LLM Decision)</Badge>
      </div>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Deterministic Launch Readiness Assessment</CardTitle>
              <CardDescription>
                Evaluates blocking violations, snapshot quality, unverified checks, and coverage.
              </CardDescription>
            </div>
            {latestAssessment ? (
              <Badge
                variant={
                  latestAssessment.decision === "READY"
                    ? "success"
                    : latestAssessment.decision === "BLOCKED"
                      ? "destructive"
                      : "warning"
                }
              >
                {latestAssessment.decision}
              </Badge>
            ) : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          {canEvaluate ? (
            <div className="flex flex-wrap items-end gap-3">
              <div className="min-w-[260px] flex-1 space-y-1.5">
                <Label htmlFor="readiness-run">Simulation Run</Label>
                <Select
                  id="readiness-run"
                  value={effectiveRunId}
                  onChange={(e) => setSelectedRunId(e.target.value)}
                >
                  {runs.length === 0 ? (
                    <option value="">No simulation runs found</option>
                  ) : (
                    runs.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.status.toUpperCase()} — {r.id.slice(0, 8)} ({r.completed_journeys}/
                        {r.total_journeys} journeys)
                      </option>
                    ))
                  )}
                </Select>
              </div>
              <Button
                disabled={!effectiveRunId || evaluateMutation.isPending}
                onClick={() => evaluateMutation.mutate(effectiveRunId)}
              >
                {evaluateMutation.isPending ? "Evaluating..." : "Evaluate Launch Readiness"}
              </Button>
            </div>
          ) : null}

          {latestAssessment ? (
            <div className="space-y-2 rounded-md border bg-muted/20 p-3 text-xs">
              <div className="font-mono">
                Decision: <strong>{latestAssessment.decision}</strong> · Policy{" "}
                {latestAssessment.policy_version} · Blocking Findings:{" "}
                {latestAssessment.blocking_finding_ids.length}
              </div>
              {latestAssessment.inconclusive_reasons.length > 0 ? (
                <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
                  {latestAssessment.inconclusive_reasons.map((reason) => (
                    <li key={reason}>{reason}</li>
                  ))}
                </ul>
              ) : null}
              <p className="text-muted-foreground">
                Estimated Simulated Exposure (Estimate Only, Not Realized Loss):{" "}
                <strong>
                  {String(latestAssessment.financial_exposure_summary.currency ?? "USD")}{" "}
                  {String(
                    latestAssessment.financial_exposure_summary.total_estimated_exposure ?? "0.00"
                  )}
                </strong>
              </p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <CardTitle>Findings ({findings.length})</CardTitle>
            <div className="flex flex-wrap gap-2">
              <Select
                aria-label="Filter by severity"
                className="w-36"
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
              >
                <option value="">All Severities</option>
                <option value="critical">critical</option>
                <option value="high">high</option>
                <option value="medium">medium</option>
                <option value="low">low</option>
              </Select>
              <Select
                aria-label="Filter by status"
                className="w-36"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="">All Statuses</option>
                <option value="open">open</option>
                <option value="acknowledged">acknowledged</option>
                <option value="resolved">resolved</option>
              </Select>
              <Input
                aria-label="Filter by SKU"
                className="w-36"
                placeholder="Filter SKU"
                value={skuFilter}
                onChange={(e) => setSkuFilter(e.target.value)}
              />
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {findings.length === 0 ? (
            <EmptyState
              title="No findings match current filters"
              description="Confirmed invariant violations from simulation runs appear here with evidence chains."
            />
          ) : (
            <div className="grid gap-4 lg:grid-cols-5">
              <div className="divide-y rounded-md border lg:col-span-2">
                {findings.map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setSelectedFindingId(f.id)}
                    className={`w-full space-y-1 p-3 text-left text-xs transition-colors hover:bg-muted/40 ${
                      activeFindingId === f.id ? "bg-muted/60" : ""
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">{f.title}</span>
                      <Badge variant={f.severity === "critical" ? "destructive" : "secondary"}>
                        {f.severity}
                      </Badge>
                    </div>
                    <div className="flex items-center gap-2 text-muted-foreground">
                      <span>{f.finding_status}</span>
                      <span>·</span>
                      <span>{f.novelty_label}</span>
                    </div>
                  </button>
                ))}
              </div>

              {activeDetail ? (
                <div className="space-y-4 rounded-md border p-4 text-xs lg:col-span-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold">{activeDetail.title}</h3>
                      <p className="font-mono text-[11px] text-muted-foreground">
                        Config: {activeDetail.business_configuration_version_id} · Snapshot:{" "}
                        {activeDetail.snapshot_id}
                      </p>
                    </div>
                    <Badge variant="outline">{activeDetail.finding_status}</Badge>
                  </div>

                  {explainMutation.isError ? (
                    <Alert variant="destructive">
                      <AlertDescription>
                        {explainMutation.error instanceof ApiError
                          ? explainMutation.error.message
                          : "AI explanation failed."}
                      </AlertDescription>
                    </Alert>
                  ) : null}

                  <div className="space-y-1">
                    <p>
                      <strong>Expected:</strong> {activeDetail.expected_result}
                    </p>
                    <p>
                      <strong>Actual:</strong> {activeDetail.actual_result}
                    </p>
                  </div>

                  {activeDetail.financial_exposure ? (
                    <div className="rounded border bg-muted/20 p-2.5">
                      <p className="font-semibold">
                        Estimated Exposure: {activeDetail.financial_exposure.currency}{" "}
                        {activeDetail.financial_exposure.estimated_amount} (
                        {activeDetail.financial_exposure.uncertainty} uncertainty)
                      </p>
                      <p className="text-muted-foreground">
                        {activeDetail.financial_exposure.disclaimer} Formula:{" "}
                        <code>{activeDetail.financial_exposure.formula}</code> · Horizon:{" "}
                        {activeDetail.financial_exposure.time_horizon}
                      </p>
                    </div>
                  ) : null}

                  {canWriteFinding ? (
                    <div className="flex flex-wrap gap-2">
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={explainMutation.isPending}
                        onClick={() => explainMutation.mutate({ id: activeDetail.id })}
                      >
                        Explain Root Cause (AI)
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        disabled={retestMutation.isPending}
                        onClick={() => retestMutation.mutate({ id: activeDetail.id })}
                      >
                        Retest Finding
                      </Button>
                      {activeDetail.finding_status === "open" ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() =>
                            statusMutation.mutate({ id: activeDetail.id, status: "acknowledged" })
                          }
                        >
                          Acknowledge
                        </Button>
                      ) : null}
                    </div>
                  ) : null}

                  {activeDetail.ai_explanation ? (
                    <div className="space-y-1.5 rounded border p-2.5">
                      <div className="flex items-center justify-between">
                        <span className="font-semibold">AI-Assisted Root-Cause Analysis</span>
                        <Badge variant="secondary">AI-Assisted</Badge>
                      </div>
                      <p>{activeDetail.ai_explanation.summary}</p>
                      <p className="font-semibold">Confirmed Facts:</p>
                      <ul className="list-disc pl-4">
                        {activeDetail.ai_explanation.confirmed_facts.map((fact) => (
                          <li key={fact}>{fact}</li>
                        ))}
                      </ul>
                      <p className="font-semibold">Hypotheses:</p>
                      <ul className="list-disc pl-4 text-muted-foreground">
                        {activeDetail.ai_explanation.hypotheses.map((hyp) => (
                          <li key={hyp}>{hyp}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}

                  <div>
                    <p className="mb-1 font-semibold">
                      Retest & Status History ({activeDetail.history.length})
                    </p>
                    <div className="divide-y rounded border">
                      {activeDetail.history.map((h) => (
                        <div key={h.id} className="flex justify-between p-2">
                          <span>
                            <strong>{h.event_type}</strong> — {h.note}
                          </span>
                          <span className="text-muted-foreground">{h.new_status}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
