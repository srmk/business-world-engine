import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Download, FileDown, RotateCcw, ShieldCheck } from "lucide-react";
import { useMemo } from "react";
import { Link, useLocation, useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  decideSimulationFix,
  fetchSimulationChecks,
  fetchSimulationDetails,
  fetchSimulationEvents,
  fetchSimulationFindings,
  fetchSimulationFixHistory,
  fetchSimulationResults,
  fetchSimulations,
  launchReviewedSimulation,
  retestSimulation,
} from "@/services/simulationService";
import { ApiError } from "@/services/apiClient";
import type {
  PublicSimulationEvent,
  SimulationCheckResult,
  SimulationFindingSummary,
  SimulationFixHistoryEntry,
} from "@/types/api";
import { formatUtcTimestamp } from "@/utils/format";

const FIX_PROPOSALS: Record<
  string,
  { title: string; proposedChange: string; expectedResult: string }
> = {
  CHECK_1_MINIMUM_PROFIT_MARGIN: {
    title: "Prevent coupon stacking below cost",
    proposedChange:
      "Enforce the configured minimum-margin floor after all eligible discounts and reject below-cost totals.",
    expectedResult: "The checkout cannot commit a price below cost or the configured margin floor.",
  },
  CHECK_2_INVENTORY_CONSISTENCY: {
    title: "Prevent shared-inventory overselling",
    proposedChange:
      "Use atomic stock deduction against the shared ecommerce and physical-store inventory pool.",
    expectedResult: "Only one channel can commit the final available unit.",
  },
  CHECK_4_LOYALTY_POINTS_REVERSAL: {
    title: "Reconcile loyalty points after refunds",
    proposedChange:
      "Reverse eligible earned or redeemed points as part of the qualifying refund workflow.",
    expectedResult: "The loyalty ledger reflects the completed refund consistently.",
  },
};

const DECISION_STATUSES = new Set(["approved", "rejected"]);

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function textValue(value: unknown): string | null {
  return typeof value === "string" && value.trim() ? value : null;
}

function requestedSimulationId(state: unknown): string | null {
  const record = asRecord(state);
  return textValue(record?.simulationId);
}

function badgeVariant(status: string): "success" | "destructive" | "warning" | "outline" {
  const normalized = status.toUpperCase();
  if (normalized === "READY" || normalized === "PASS" || normalized === "VERIFIED_FIXED") {
    return "success";
  }
  if (normalized === "LAUNCH BLOCKED" || normalized === "BLOCKED" || normalized === "FAIL") {
    return "destructive";
  }
  if (
    normalized === "WARNING" ||
    normalized === "REJECTED" ||
    normalized === "INCONCLUSIVE" ||
    normalized === "VERIFICATION_FAILED" ||
    normalized === "READY NOT CONFIRMED" ||
    normalized === "REQUIRES REVIEW"
  ) {
    return "warning";
  }
  return "outline";
}

function formatVerdict(verdict: string): string {
  const normalized = verdict.toUpperCase();
  if (normalized === "READY") return "READY TO LAUNCH";
  if (normalized === "BLOCKED" || normalized === "LAUNCH BLOCKED") return "LAUNCH BLOCKED";
  return normalized.replace(/_/g, " ");
}

function decisionForFinding(
  history: SimulationFixHistoryEntry[],
  findingId: string
): SimulationFixHistoryEntry | undefined {
  const entries = history.filter((entry) => entry.finding_id === findingId);
  return [...entries].reverse().find((entry) => DECISION_STATUSES.has(entry.verification_status));
}

function isApproved(
  history: SimulationFixHistoryEntry[],
  findingId: string
): boolean {
  const decision = decisionForFinding(history, findingId);
  return decision?.verification_status === "approved";
}

function csvCell(value: unknown): string {
  const text = Array.isArray(value) ? value.join("; ") : String(value ?? "");
  return `"${text.replace(/"/g, '""')}"`;
}

function downloadText(filename: string, content: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

function findCheckForFinding(
  checks: SimulationCheckResult[],
  finding: SimulationFindingSummary
): SimulationCheckResult | undefined {
  return checks.find((check) => check.invariant_id === finding.invariant_id);
}

function formatCheckStatus(check: SimulationCheckResult | undefined): string {
  return check?.status ?? "PENDING SIMULATION VALIDATION";
}

function eventEvidence(
  ids: string[],
  events: PublicSimulationEvent[]
): PublicSimulationEvent[] {
  const idSet = new Set(ids);
  return events.filter((event) => idSet.has(event.id));
}

function comparisonStatus(
  checks: SimulationCheckResult[],
  checkCode: string
): string {
  return checks.find((check) => check.check_code === checkCode)?.status ?? "Not recorded";
}

export function FindingsWorkspace() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const simulationListQuery = useQuery({
    queryKey: ["simulations"],
    queryFn: fetchSimulations,
    enabled: isDemo,
  });
  const selectedSimulationId =
    searchParams.get("simulationId") ??
    requestedSimulationId(location.state) ??
    simulationListQuery.data?.find((simulation) => simulation.status.toUpperCase() === "COMPLETED")
      ?.id ??
    null;
  const compareSimulationId = searchParams.get("compareTo");

  const detailsQuery = useQuery({
    queryKey: ["simulation-details", selectedSimulationId],
    queryFn: () => fetchSimulationDetails(selectedSimulationId!),
    enabled: isDemo && Boolean(selectedSimulationId),
  });
  const completed = detailsQuery.data?.status.toUpperCase() === "COMPLETED";
  const resultsQuery = useQuery({
    queryKey: ["simulation-results", selectedSimulationId],
    queryFn: () => fetchSimulationResults(selectedSimulationId!),
    enabled: isDemo && completed,
    retry: false,
  });
  const checksQuery = useQuery({
    queryKey: ["simulation-checks", selectedSimulationId],
    queryFn: () => fetchSimulationChecks(selectedSimulationId!),
    enabled: isDemo && completed,
  });
  const findingsQuery = useQuery({
    queryKey: ["simulation-findings", selectedSimulationId],
    queryFn: () => fetchSimulationFindings(selectedSimulationId!),
    enabled: isDemo && completed,
  });
  const eventsQuery = useQuery({
    queryKey: ["simulation-events", selectedSimulationId],
    queryFn: () => fetchSimulationEvents(selectedSimulationId!),
    enabled: isDemo && completed,
  });
  const fixHistoryQuery = useQuery({
    queryKey: ["simulation-fixes", selectedSimulationId],
    queryFn: () => fetchSimulationFixHistory(selectedSimulationId!),
    enabled: isDemo && completed,
  });

  const compareDetailsQuery = useQuery({
    queryKey: ["simulation-details", compareSimulationId],
    queryFn: () => fetchSimulationDetails(compareSimulationId!),
    enabled: isDemo && Boolean(compareSimulationId) && compareSimulationId !== selectedSimulationId,
  });
  const compareCompleted = compareDetailsQuery.data?.status.toUpperCase() === "COMPLETED";
  const compareResultsQuery = useQuery({
    queryKey: ["simulation-results", compareSimulationId],
    queryFn: () => fetchSimulationResults(compareSimulationId!),
    enabled: isDemo && compareCompleted,
    retry: false,
  });
  const compareChecksQuery = useQuery({
    queryKey: ["simulation-checks", compareSimulationId],
    queryFn: () => fetchSimulationChecks(compareSimulationId!),
    enabled: isDemo && compareCompleted,
  });

  const decisionMutation = useMutation({
    mutationFn: ({
      findingId,
      decision,
    }: {
      findingId: string;
      decision: "approve" | "reject";
    }) => decideSimulationFix(selectedSimulationId!, findingId, decision),
    onSuccess: async () => {
      await queryClient.invalidateQueries({
        queryKey: ["simulation-fixes", selectedSimulationId],
      });
    },
  });
  const retestMutation = useMutation({
    mutationFn: () => retestSimulation(selectedSimulationId!),
    onSuccess: async (simulation) => {
      await queryClient.invalidateQueries({ queryKey: ["simulations"] });
      navigate(
        `/simulations/${simulation.id}/live?compareTo=${encodeURIComponent(selectedSimulationId!)}`
      );
    },
  });
  const priceAnomalyMutation = useMutation({
    mutationFn: async () => {
      const details = detailsQuery.data;
      if (!details) throw new Error("Simulation configuration is not available.");
      return launchReviewedSimulation({
        name: `${details.name} - Price anomaly test`,
        shopper_count: details.sessions.length,
        execute_in_background: true,
        campaign_id: details.campaign_id,
        simulation_mode: details.simulation_mode === "VULNERABLE" ? "VULNERABLE" : "FIXED",
        concurrency_level: details.concurrency_level ?? 5,
        max_tool_calls_per_shopper: details.max_tool_calls_per_shopper ?? 8,
        seed: details.seed ?? 42,
        reset_sandbox_state: true,
        inject_price_anomaly: true,
        injected_anomaly_price: "0.01",
      });
    },
    onSuccess: async (simulation) => {
      await queryClient.invalidateQueries({ queryKey: ["simulations"] });
      navigate(
        `/simulations/${simulation.id}/live?compareTo=${encodeURIComponent(selectedSimulationId!)}`
      );
    },
  });

  const results = resultsQuery.data;
  const checks = checksQuery.data ?? [];
  const findings =
    findingsQuery.data?.length ? findingsQuery.data : results?.findings ?? findingsQuery.data ?? [];
  const fixHistory = fixHistoryQuery.data ?? [];
  const events = eventsQuery.data ?? [];
  const failedChecks = checks.filter((check) => check.status === "FAIL");
  const allFailedChecksApproved =
    failedChecks.length > 0 &&
    failedChecks.every((check) => {
      const finding = findings.find((item) => item.invariant_id === check.invariant_id);
      return Boolean(
        finding &&
          FIX_PROPOSALS[check.check_code] &&
          isApproved(fixHistory, finding.id)
      );
    });
  const executiveSummary = asRecord(results?.executive_summary);
  const reportCampaign = asRecord(asRecord(results?.report_payload)?.campaign);
  const campaignName = textValue(reportCampaign?.name) ?? detailsQuery.data?.campaign_id;
  const riskPayload = asRecord(asRecord(results?.report_payload)?.financial_risk);
  const riskConfig = asRecord(riskPayload?.assumptions_config);
  const riskBreakdown = Array.isArray(riskPayload?.calculation_breakdown)
    ? riskPayload.calculation_breakdown
    : results?.calculation_breakdown ?? [];
  const riskSummaryItems: [string, unknown][] = [
    ["Model", riskConfig?.model_mode],
    ["Campaign volume", riskConfig?.estimated_campaign_volume],
    ["Overlap deduction (INR)", riskPayload?.total_overlap_deduction_inr],
  ];
  const comparisonRows = useMemo(
    () =>
      (checksQuery.data ?? []).map((check) => ({
        check,
        initialStatus: compareChecksQuery.data
          ? comparisonStatus(compareChecksQuery.data, check.check_code)
          : null,
      })),
    [checksQuery.data, compareChecksQuery.data]
  );

  if (!isDemo) {
    return (
      <Alert variant="warning">
        <AlertTitle>Findings are not available for this retailer yet</AlertTitle>
        <AlertDescription>
          The current simulation and remediation APIs are restricted to the UrbanStyle demo.
          Demo findings are withheld for this account.
        </AlertDescription>
      </Alert>
    );
  }

  if (simulationListQuery.isLoading) {
    return <LoadingState label="Loading simulation history" />;
  }
  if (simulationListQuery.error) {
    return (
      <ErrorState
        title="Unable to load simulation history"
        message={simulationListQuery.error.message}
        correlationId={
          simulationListQuery.error instanceof ApiError
            ? simulationListQuery.error.correlationId
            : null
        }
        onRetry={() => void simulationListQuery.refetch()}
      />
    );
  }
  if (!selectedSimulationId) {
    return (
      <EmptyState
        title="No completed simulation runs"
        description="Complete a simulation to review its verified findings and readiness verdict."
        action={<Link to="/simulations/review">Start a simulation</Link>}
      />
    );
  }
  if (detailsQuery.isLoading) return <LoadingState label="Loading simulation details" />;
  if (detailsQuery.error) {
    return (
      <ErrorState
        title="Unable to load simulation details"
        message={detailsQuery.error.message}
        onRetry={() => void detailsQuery.refetch()}
      />
    );
  }
  if (!detailsQuery.data) return null;
  if (!completed) {
    return (
      <Alert variant="warning">
        <AlertTitle>Simulation results are not ready</AlertTitle>
        <AlertDescription>
          This run is {detailsQuery.data.status.toLowerCase()}. Review findings after the backend
          completes its deterministic checks.
          <Button
            className="ml-3"
            size="sm"
            variant="outline"
            onClick={() =>
              navigate(`/simulations/${selectedSimulationId}/live`)
            }
          >
            View live simulation
          </Button>
        </AlertDescription>
      </Alert>
    );
  }
  if (resultsQuery.isLoading || checksQuery.isLoading || findingsQuery.isLoading) {
    return <LoadingState label="Loading verified findings and safety checks" />;
  }
  if (resultsQuery.error || checksQuery.error || findingsQuery.error) {
    const error = resultsQuery.error ?? checksQuery.error ?? findingsQuery.error;
    return (
      <ErrorState
        title="Unable to load verified simulation results"
        message={error instanceof Error ? error.message : "The backend results are unavailable."}
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={() => {
          void resultsQuery.refetch();
          void checksQuery.refetch();
          void findingsQuery.refetch();
        }}
      />
    );
  }
  if (!results) return null;

  const allMandatoryChecksPassed =
    checks.length === 4 && checks.every((check) => check.status === "PASS");
  const readinessConfirmed =
    results.final_verdict === "READY" && allMandatoryChecksPassed;
  const isBlocked =
    results.final_verdict === "BLOCKED" || results.final_verdict === "LAUNCH BLOCKED";
  const verdict =
    results.final_verdict === "READY" && !allMandatoryChecksPassed
      ? "READY NOT CONFIRMED"
      : formatVerdict(results.final_verdict);
  const fileStem = `urbanstyle-${selectedSimulationId}`;
  const downloadReport = () => {
    downloadText(
      `${fileStem}-report.json`,
      JSON.stringify(
        {
          simulation: detailsQuery.data,
          results,
          checks,
          events,
          fix_history: fixHistory,
          comparison: compareResultsQuery.data
            ? {
                simulation: compareDetailsQuery.data,
                results: compareResultsQuery.data,
                checks: compareChecksQuery.data,
              }
            : null,
        },
        null,
        2
      ),
      "application/json"
    );
  };
  const exportFindings = () => {
    const header = [
      "Finding ID",
      "Title",
      "Severity",
      "Status",
      "Check",
      "Expected",
      "Observed",
      "Evidence Event IDs",
    ];
    const rows = findings.map((finding) => {
      const check = findCheckForFinding(checks, finding);
      return [
        finding.id,
        finding.title,
        finding.severity,
        finding.status,
        check?.name ?? finding.invariant_code,
        finding.expected_behavior,
        finding.actual_behavior,
        finding.evidence_event_ids,
      ];
    });
    downloadText(
      `${fileStem}-findings.csv`,
      [header, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n"),
      "text/csv;charset=utf-8"
    );
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-primary">UrbanStyle · Demo Environment</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Findings &amp; Readiness</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {detailsQuery.data.name} · Campaign {campaignName} · Simulation ID{" "}
            <span className="font-mono">{selectedSimulationId}</span>
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            Completed{" "}
            {detailsQuery.data.completed_at
              ? formatUtcTimestamp(detailsQuery.data.completed_at)
              : formatUtcTimestamp(results.generated_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={badgeVariant(results.final_verdict)}>{verdict}</Badge>
          <label className="sr-only" htmlFor="simulation-select">
            Select simulation run
          </label>
          <select
            id="simulation-select"
            className="h-9 rounded-md border bg-background px-3 text-sm"
            value={selectedSimulationId}
            onChange={(event) => {
              const next = new URLSearchParams(searchParams);
              next.set("simulationId", event.target.value);
              next.delete("compareTo");
              setSearchParams(next);
            }}
          >
            {simulationListQuery.data?.map((simulation) => (
              <option key={simulation.id} value={simulation.id}>
                {simulation.name} · {simulation.status}
              </option>
            ))}
          </select>
        </div>
      </header>

      <Card
        className={
          readinessConfirmed
            ? "border-emerald-300 bg-emerald-50/40"
            : isBlocked
              ? "border-red-300 bg-red-50/40"
              : "border-amber-300 bg-amber-50/40"
        }
      >
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            {readinessConfirmed ? (
              <ShieldCheck className="h-5 w-5 text-emerald-700" />
            ) : (
              <AlertTriangle className="h-5 w-5 text-red-700" />
            )}
            {verdict}
          </CardTitle>
          <CardDescription>
            Backend deterministic verdict · Policy {results.policy_version} ·{" "}
            {results.total_shoppers} shoppers executed
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {textValue(executiveSummary?.headline) ? (
            <h2 className="font-semibold">{textValue(executiveSummary?.headline)}</h2>
          ) : null}
          {results.final_verdict === "READY" && !allMandatoryChecksPassed ? (
            <Alert variant="warning">
              <AlertTitle>Readiness is not confirmed</AlertTitle>
              <AlertDescription>
                The backend verdict says READY, but all four persisted safety checks are not present
                and passing. READY is withheld until the check evidence agrees.
              </AlertDescription>
            </Alert>
          ) : null}
          <p className="text-sm">
            {textValue(executiveSummary?.verdict_context) ??
              results.verdict_reasons.join(" ") ??
              "The readiness engine recorded a deterministic result for this simulation."}
          </p>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ["Critical findings", results.critical_findings_count],
              ["High-risk findings", results.high_findings_count],
              ["Checks passed", checks.filter((check) => check.status === "PASS").length],
              ["Checks failed", checks.filter((check) => check.status === "FAIL").length],
              ["Shoppers completed", `${results.completed_shoppers} / ${results.total_shoppers}`],
            ].map(([label, value]) => (
              <div key={label} className="rounded-md border bg-background p-3">
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="mt-1 text-lg font-semibold">{value}</p>
              </div>
            ))}
          </div>
          <div className="rounded-md border border-amber-300 bg-amber-50 p-4">
            <p className="text-sm font-medium">Estimated financial exposure</p>
            <p className="mt-1 text-2xl font-semibold">
              ₹{results.total_estimated_exposure_inr}
            </p>
            <p className="mt-1 text-xs text-amber-950">
              Illustrative estimated exposure — based on simulation assumptions, not actual or
              guaranteed financial loss.
            </p>
            <div className="mt-3 grid gap-2 text-xs sm:grid-cols-2">
              {riskSummaryItems
                .filter(([, value]) => value !== undefined && value !== null)
                .map(([label, value]) => (
                  <p key={String(label)}>
                    <span className="text-amber-900">{label}:</span> {String(value)}
                  </p>
                ))}
            </div>
            {results.risk_assumptions.length ? (
              <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-amber-950">
                {results.risk_assumptions.map((assumption) => (
                  <li key={assumption}>{assumption}</li>
                ))}
              </ul>
            ) : null}
            {riskBreakdown.length ? (
              <details className="mt-3">
                <summary className="cursor-pointer text-xs font-medium">
                  View calculation breakdown
                </summary>
                <pre className="mt-2 max-h-72 overflow-auto rounded bg-white/70 p-3 text-xs">
                  {JSON.stringify(riskBreakdown, null, 2)}
                </pre>
              </details>
            ) : null}
          </div>
        </CardContent>
      </Card>

      {results.verdict_reasons.length ? (
        <Alert variant={readinessConfirmed ? "default" : "destructive"}>
          <AlertTitle>Readiness rationale</AlertTitle>
          <AlertDescription>
            <ul className="list-disc space-y-1 pl-5">
              {results.verdict_reasons.map((reason) => <li key={reason}>{reason}</li>)}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}

      {checksQuery.data?.length ? (
        <section className="space-y-3">
          <div>
            <h2 className="text-lg font-semibold">Deterministic safety checks</h2>
            <p className="text-sm text-muted-foreground">
              Statuses and evidence are returned by the backend safety engine.
            </p>
          </div>
          <div className="grid gap-3 lg:grid-cols-2">
            {checks.map((check) => {
              const finding = findings.find((item) => item.invariant_id === check.invariant_id);
              const evidenceEvents = eventEvidence(
                finding?.evidence_event_ids ?? [],
                events
              );
              const explanation = asRecord(finding?.ai_explanation);
              const rootCause = asRecord(explanation?.root_cause);
              const recommendation = asRecord(explanation?.recommendation);
              const proposal = FIX_PROPOSALS[check.check_code];
              const latestDecision = finding
                ? decisionForFinding(fixHistory, finding.id)
                : undefined;
              const historyForFinding = finding
                ? fixHistory.filter((item) => item.finding_id === finding.id)
                : [];
              const verification = [...historyForFinding]
                .reverse()
                .find((item) => item.retest_simulation_id)?.verification_status;
              return (
                <Card key={check.id ?? check.check_code}>
                  <CardHeader>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <CardTitle className="text-base">{check.name}</CardTitle>
                        <CardDescription className="mt-1">
                          {finding?.title ?? check.invariant_code}
                        </CardDescription>
                      </div>
                      <Badge variant={badgeVariant(formatCheckStatus(check))}>
                        {formatCheckStatus(check)}
                      </Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-sm">
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="rounded-md bg-muted/40 p-3">
                        <p className="text-xs font-medium text-muted-foreground">Expected</p>
                        <p className="mt-1">{check.expected_behavior}</p>
                      </div>
                      <div className="rounded-md bg-muted/40 p-3">
                        <p className="text-xs font-medium text-muted-foreground">Observed</p>
                        <p className="mt-1">{check.actual_behavior}</p>
                      </div>
                    </div>
                    {check.affected_transaction ? (
                      <details className="rounded-md border p-3">
                        <summary className="cursor-pointer font-medium">
                          Affected transaction evidence
                        </summary>
                        <pre className="mt-2 max-h-48 overflow-auto rounded bg-muted/50 p-2 text-xs">
                          {JSON.stringify(check.affected_transaction, null, 2)}
                        </pre>
                      </details>
                    ) : null}
                    {Object.keys(check.evidence).length ? (
                      <details className="rounded-md border p-3">
                        <summary className="cursor-pointer font-medium">
                          Deterministic check evidence
                        </summary>
                        <pre className="mt-2 max-h-48 overflow-auto rounded bg-muted/50 p-2 text-xs">
                          {JSON.stringify(check.evidence, null, 2)}
                        </pre>
                      </details>
                    ) : null}

                    {finding ? (
                      <details className="rounded-md border p-3">
                        <summary className="cursor-pointer font-medium">
                          Evidence and root cause
                        </summary>
                        <div className="mt-3 space-y-3">
                          {textValue(rootCause?.summary) ? (
                            <p><strong>Root cause:</strong> {textValue(rootCause?.summary)}</p>
                          ) : null}
                          {textValue(rootCause?.mechanism) ? (
                            <p><strong>Mechanism:</strong> {textValue(rootCause?.mechanism)}</p>
                          ) : null}
                          {textValue(rootCause?.affected_flow) ? (
                            <p><strong>Affected flow:</strong> {textValue(rootCause?.affected_flow)}</p>
                          ) : null}
                          {finding.affected_entities.length ? (
                            <div>
                              <p className="font-medium">Affected products or transactions</p>
                              <pre className="mt-1 max-h-48 overflow-auto rounded bg-muted/50 p-2 text-xs">
                                {JSON.stringify(finding.affected_entities, null, 2)}
                              </pre>
                            </div>
                          ) : null}
                          {evidenceEvents.length ? (
                            <div>
                              <p className="font-medium">Simulation event evidence</p>
                              <ul className="mt-1 space-y-2">
                                {evidenceEvents.map((event) => (
                                  <li key={event.id} className="rounded bg-muted/40 p-2 text-xs">
                                    <p>
                                      {formatUtcTimestamp(event.created_at)} ·{" "}
                                      {event.command_name.replace(/_/g, " ")} ·{" "}
                                      {event.channel_type} · {event.status}
                                    </p>
                                    <p className="mt-1 font-mono text-muted-foreground">{event.id}</p>
                                  </li>
                                ))}
                              </ul>
                            </div>
                          ) : finding.evidence_event_ids.length ? (
                            <p className="text-xs text-muted-foreground">
                              Evidence references exist, but event details could not be loaded.
                            </p>
                          ) : null}
                          {recommendation ? (
                            <div className="rounded-md border border-blue-200 bg-blue-50 p-3">
                              <p className="font-medium">
                                AI recommendation: {textValue(recommendation.title) ?? "Available"}
                              </p>
                              {Array.isArray(recommendation.recommended_actions) ? (
                                <ul className="mt-1 list-disc space-y-1 pl-5">
                                  {recommendation.recommended_actions
                                    .filter((item): item is string => typeof item === "string")
                                    .map((item) => <li key={item}>{item}</li>)}
                                </ul>
                              ) : null}
                              {textValue(recommendation.expected_effect) ? (
                                <p className="mt-2">
                                  <strong>Expected effect:</strong>{" "}
                                  {textValue(recommendation.expected_effect)}
                                </p>
                              ) : null}
                              <p className="mt-2 text-xs text-blue-900">
                                Recommendation only. Backend remediation uses a separate
                                allowlisted deterministic rule.
                              </p>
                            </div>
                          ) : (
                            <p className="text-xs text-muted-foreground">
                              AI explanation was not attached to this finding.
                            </p>
                          )}
                        </div>
                      </details>
                    ) : null}

                    {proposal && finding && check.status === "FAIL" ? (
                      <div className="rounded-md border border-primary/30 bg-primary/5 p-3">
                        <p className="font-semibold">{proposal.title}</p>
                        <p className="mt-1 text-xs text-muted-foreground">
                          <strong>Proposed deterministic change:</strong> {proposal.proposedChange}
                        </p>
                        <p className="mt-2 text-xs">
                          <strong>Expected result:</strong> {proposal.expectedResult}
                        </p>
                        {latestDecision ? (
                          <div className="mt-3 flex flex-wrap items-center gap-2">
                            <Badge variant={badgeVariant(latestDecision.verification_status)}>
                              {latestDecision.verification_status.replace(/_/g, " ")}
                            </Badge>
                            {verification ? (
                              <span className="text-xs text-muted-foreground">
                                Retest: {verification.replace(/_/g, " ")}
                              </span>
                            ) : null}
                            <p className="w-full text-xs text-muted-foreground">
                              {latestDecision.description}
                            </p>
                            <details className="w-full text-xs">
                              <summary className="cursor-pointer font-medium">
                                Approved rule patch
                              </summary>
                              <pre className="mt-1 max-h-40 overflow-auto rounded bg-background p-2">
                                {JSON.stringify(latestDecision.patch_payload, null, 2)}
                              </pre>
                            </details>
                          </div>
                        ) : (
                          <div className="mt-3 flex flex-wrap gap-2">
                            <Button
                              size="sm"
                              disabled={decisionMutation.isPending || fixHistoryQuery.isLoading}
                              onClick={() =>
                                decisionMutation.mutate({
                                  findingId: finding.id,
                                  decision: "approve",
                                })
                              }
                            >
                              Approve fix
                            </Button>
                            <Button
                              size="sm"
                              variant="outline"
                              disabled={decisionMutation.isPending || fixHistoryQuery.isLoading}
                              onClick={() =>
                                decisionMutation.mutate({
                                  findingId: finding.id,
                                  decision: "reject",
                                })
                              }
                            >
                              Reject
                            </Button>
                          </div>
                        )}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </section>
      ) : (
        <Alert>
          <AlertTitle>Safety check results are not available</AlertTitle>
          <AlertDescription>
            The backend has not returned deterministic check records for this run.
          </AlertDescription>
        </Alert>
      )}

      {decisionMutation.error || retestMutation.error || priceAnomalyMutation.error ? (
        <Alert variant="destructive">
          <AlertTitle>Remediation action was not completed</AlertTitle>
          <AlertDescription>
            {(decisionMutation.error ?? retestMutation.error ?? priceAnomalyMutation.error)
              ?.message}
          </AlertDescription>
        </Alert>
      ) : null}
      {fixHistoryQuery.error ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to load fix history</AlertTitle>
          <AlertDescription>{fixHistoryQuery.error.message}</AlertDescription>
        </Alert>
      ) : null}
      {eventsQuery.error ? (
        <Alert variant="warning">
          <AlertTitle>Event evidence is unavailable</AlertTitle>
          <AlertDescription>{eventsQuery.error.message}</AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Re-simulation</CardTitle>
          <CardDescription>
            A new run uses the same campaign, shopper assignments, seed, and source business
            snapshot. The backend applies deterministic safeguards and computes a fresh verdict.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center gap-3">
          <Button
            disabled={
              !allFailedChecksApproved ||
              retestMutation.isPending ||
              fixHistoryQuery.isLoading ||
              checksQuery.isLoading
            }
            onClick={() => retestMutation.mutate()}
          >
            <RotateCcw className="h-4 w-4" />
            {retestMutation.isPending ? "Starting retest…" : "Re-run Simulation"}
          </Button>
          {!allFailedChecksApproved ? (
            <p className="text-xs text-muted-foreground">
              Approve a supported fix for every failed check before starting a retest.
            </p>
          ) : null}
          <Button
            variant="outline"
            disabled={priceAnomalyMutation.isPending}
            onClick={() => priceAnomalyMutation.mutate()}
          >
            {priceAnomalyMutation.isPending ? "Starting test…" : "Run price anomaly test"}
          </Button>
          <p className="w-full text-xs text-muted-foreground">
            The optional test injects an out-of-range price event in the isolated simulation; it
            does not change catalog prices.
          </p>
        </CardContent>
      </Card>

      {compareSimulationId ? (
        <Card>
          <CardHeader>
            <CardTitle>Simulation comparison</CardTitle>
            <CardDescription>
              Before-and-after statuses from two persisted backend runs.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {compareResultsQuery.isLoading || compareChecksQuery.isLoading ? (
              <LoadingState label="Loading comparison run" />
            ) : compareResultsQuery.error || compareChecksQuery.error ? (
              <Alert variant="warning">
                <AlertTitle>Comparison results are unavailable</AlertTitle>
                <AlertDescription>
                  {compareResultsQuery.error instanceof Error
                    ? compareResultsQuery.error.message
                    : compareChecksQuery.error instanceof Error
                      ? compareChecksQuery.error.message
                      : "Comparison results could not be loaded."}
                </AlertDescription>
              </Alert>
            ) : compareResultsQuery.data && compareChecksQuery.data ? (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-sm">
                  <thead>
                    <tr className="border-b text-xs text-muted-foreground">
                      <th className="p-2">Metric</th>
                      <th className="p-2">Initial run</th>
                      <th className="p-2">Current run</th>
                    </tr>
                  </thead>
                  <tbody>
                    {comparisonRows.map(({ check, initialStatus }) => (
                      <tr key={check.check_code} className="border-b">
                        <th className="p-2 font-medium">{check.name}</th>
                        <td className="p-2">{initialStatus ?? "Loading"}</td>
                        <td className="p-2">{check.status}</td>
                      </tr>
                    ))}
                    <tr>
                      <th className="p-2 font-medium">Final verdict</th>
                      <td className="p-2">{compareResultsQuery.data.final_verdict}</td>
                      <td className="p-2">{results.final_verdict}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">
                No completed initial run is available for comparison.
              </p>
            )}
          </CardContent>
        </Card>
      ) : null}

      <Card id="fix-history">
        <CardHeader>
          <CardTitle>Fix history</CardTitle>
          <CardDescription>
            Approval decisions and retest outcomes are persisted by the backend.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {fixHistoryQuery.isLoading ? (
            <LoadingState label="Loading persisted fix history" />
          ) : fixHistory.length ? (
            fixHistory.map((entry) => (
              <div key={entry.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3">
                <div>
                  <p className="text-sm font-medium">{entry.finding_title}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {entry.fix_type} · {entry.applied_by} · {formatUtcTimestamp(entry.applied_at)}
                  </p>
                  {entry.retest_simulation_id ? (
                    <p className="mt-1 break-all font-mono text-xs text-muted-foreground">
                      Retest {entry.retest_simulation_id}
                    </p>
                  ) : null}
                </div>
                <Badge variant={badgeVariant(entry.verification_status)}>
                  {entry.verification_status.replace(/_/g, " ")}
                </Badge>
              </div>
            ))
          ) : (
            <p className="text-sm text-muted-foreground">No fix decisions recorded for this run.</p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Final report and history</CardTitle>
          <CardDescription>
            Exported data is assembled from persisted simulation results, events, and fix records.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={downloadReport}>
            <FileDown className="h-4 w-4" />
            Download Report (JSON)
          </Button>
          <Button variant="outline" onClick={exportFindings}>
            <Download className="h-4 w-4" />
            Export Findings (CSV)
          </Button>
          <Link className="inline-flex h-9 items-center rounded-md border px-3 text-sm" to="/simulations">
            View Simulation History
          </Link>
          <a className="inline-flex h-9 items-center rounded-md border px-3 text-sm" href="#fix-history">
            View Fix History
          </a>
          <Link className="inline-flex h-9 items-center rounded-md border px-3 text-sm" to="/simulations/review">
            Start New Simulation
          </Link>
          <Link
            className="inline-flex h-9 items-center rounded-md border px-3 text-sm"
            to="/reports"
            state={{ simulationId: selectedSimulationId }}
          >
            Open report workspace
          </Link>
        </CardContent>
      </Card>
    </div>
  );
}
