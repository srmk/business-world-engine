import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { ApiError } from "@/api/client";
import {
  downloadReportArtifact,
  exportReport,
  fetchBiDashboard,
  generateReport,
  getReportDetail,
  listReports,
} from "@/api/reports";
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
import type { ReportArtifact } from "@/types/api";

function getDecisionBadgeVariant(
  decision: string | null | undefined,
): "default" | "secondary" | "destructive" | "outline" {
  if (decision === "READY") return "default";
  if (decision === "BLOCKED") return "destructive";
  return "secondary";
}

function formatErrorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Unexpected error while loading reporting data.";
}

export function ReportsPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWriteReport = hasPermission("reports:write");
  const canExportReport = hasPermission("reports:export");

  const [selectedRunId, setSelectedRunId] = useState("");
  const [reportTitle, setReportTitle] = useState("");
  const [selectedReportId, setSelectedReportId] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  const dashboardQuery = useQuery({
    queryKey: ["reports", "dashboard", activeTenant?.id],
    queryFn: fetchBiDashboard,
  });

  const reportsQuery = useQuery({
    queryKey: ["reports", "list", activeTenant?.id],
    queryFn: listReports,
  });

  const runsQuery = useQuery({
    queryKey: ["simulations", "list", activeTenant?.id],
    queryFn: fetchSimulations,
  });

  const reports = reportsQuery.data ?? [];
  const runs = runsQuery.data ?? [];
  const effectiveRunId = selectedRunId || runs[0]?.id || "";
  const effectiveReportId = selectedReportId || reports[0]?.id || "";

  const reportDetailQuery = useQuery({
    queryKey: ["reports", "detail", activeTenant?.id, effectiveReportId],
    queryFn: () => getReportDetail(effectiveReportId),
    enabled: Boolean(effectiveReportId),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      generateReport({
        simulation_run_id: effectiveRunId,
        title: reportTitle.trim() ? reportTitle.trim() : undefined,
      }),
    onSuccess: async (created) => {
      setActionError(null);
      setActionNotice(`Generated immutable report "${created.title}".`);
      setSelectedReportId(created.id);
      setReportTitle("");
      await queryClient.invalidateQueries({ queryKey: ["reports"] });
    },
    onError: (err) => {
      setActionNotice(null);
      setActionError(formatErrorMessage(err));
    },
  });

  const exportMutation = useMutation({
    mutationFn: async (format: "pdf" | "csv") => {
      if (!effectiveReportId) {
        throw new Error("Select or generate a report first.");
      }
      const artifact = await exportReport(effectiveReportId, format);
      await downloadReportArtifact(effectiveReportId, artifact);
      return artifact;
    },
    onSuccess: async (artifact: ReportArtifact) => {
      setActionError(null);
      setActionNotice(`Exported and downloaded ${artifact.filename} (${artifact.byte_size} bytes).`);
      await queryClient.invalidateQueries({
        queryKey: ["reports", "detail", activeTenant?.id, effectiveReportId],
      });
    },
    onError: (err) => {
      setActionNotice(null);
      setActionError(formatErrorMessage(err));
    },
  });

  const downloadExistingMutation = useMutation({
    mutationFn: async (artifact: ReportArtifact) => {
      if (!effectiveReportId) {
        throw new Error("No report selected.");
      }
      await downloadReportArtifact(effectiveReportId, artifact);
      return artifact;
    },
    onSuccess: (artifact: ReportArtifact) => {
      setActionError(null);
      setActionNotice(`Downloaded ${artifact.filename}.`);
    },
    onError: (err) => {
      setActionNotice(null);
      setActionError(formatErrorMessage(err));
    },
  });

  if (dashboardQuery.isLoading || reportsQuery.isLoading) {
    return <LoadingState label="Loading BI dashboard and verification reports..." />;
  }

  if (dashboardQuery.isError) {
    return (
      <ErrorState
        title="Unable to load BI dashboard"
        message={formatErrorMessage(dashboardQuery.error)}
        onRetry={() => void dashboardQuery.refetch()}
      />
    );
  }

  if (reportsQuery.isError) {
    return (
      <ErrorState
        title="Unable to load simulation reports"
        message={formatErrorMessage(reportsQuery.error)}
        onRetry={() => void reportsQuery.refetch()}
      />
    );
  }

  const dashboard = dashboardQuery.data;
  const detail = reportDetailQuery.data;
  const payload = detail?.report_payload;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold tracking-tight">Reports &amp; Business Intelligence</h2>
        <p className="text-sm text-muted-foreground">
          Executive readiness trends, invariant coverage, estimated simulated exposure, and
          immutable 11-section simulation evidence reports with PDF/CSV exports.
        </p>
      </div>

      {actionError ? (
        <Alert variant="destructive">
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}

      {actionNotice ? (
        <Alert>
          <AlertDescription>{actionNotice}</AlertDescription>
        </Alert>
      ) : null}

      {dashboard ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Latest Campaign Readiness</CardDescription>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Badge variant={getDecisionBadgeVariant(dashboard.latest_readiness?.decision)}>
                    {dashboard.latest_readiness?.decision ?? "NO ASSESSMENT"}
                  </Badge>
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                {dashboard.latest_readiness
                  ? `Policy ${dashboard.latest_readiness.policy_version}`
                  : "Run readiness evaluation after simulation execution."}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Journeys &amp; Transactions</CardDescription>
                <CardTitle className="text-2xl">
                  {dashboard.total_journeys} / {dashboard.total_transactions}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                {dashboard.total_runs} simulation runs ({dashboard.succeeded_transactions} ok,{" "}
                {dashboard.rejected_transactions} rejected)
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Invariant Coverage</CardDescription>
                <CardTitle className="text-lg">
                  {dashboard.invariant_coverage.passed} pass / {dashboard.invariant_coverage.failed}{" "}
                  fail
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                Unverified checks: {dashboard.invariant_coverage.unverified}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Estimated Simulated Exposure</CardDescription>
                <CardTitle className="text-lg">
                  {dashboard.estimated_exposure.currency}{" "}
                  {dashboard.estimated_exposure.total_estimated_exposure}
                </CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground">
                Estimate only ({dashboard.estimated_exposure.supported_findings} supported,{" "}
                {dashboard.estimated_exposure.missing_exposure_findings} without formula). Not
                actual realized loss.
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Findings by Severity</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.keys(dashboard.findings_by_severity).length === 0 ? (
                  <span className="text-xs text-muted-foreground">No findings recorded.</span>
                ) : (
                  Object.entries(dashboard.findings_by_severity).map(([sev, count]) => (
                    <Badge key={sev} variant="outline">
                      {sev}: {count}
                    </Badge>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Affected Channels</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.keys(dashboard.affected_channels).length === 0 ? (
                  <span className="text-xs text-muted-foreground">None recorded.</span>
                ) : (
                  Object.entries(dashboard.affected_channels).map(([channel, count]) => (
                    <Badge key={channel} variant="secondary">
                      {channel}: {count}
                    </Badge>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-semibold">Affected Stores</CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2">
                {Object.keys(dashboard.affected_stores).length === 0 ? (
                  <span className="text-xs text-muted-foreground">None recorded.</span>
                ) : (
                  Object.entries(dashboard.affected_stores).map(([store, count]) => (
                    <Badge key={store} variant="secondary">
                      {store}: {count}
                    </Badge>
                  ))
                )}
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Campaign History</CardTitle>
                <CardDescription>Stored simulation executions across campaigns</CardDescription>
              </CardHeader>
              <CardContent>
                {dashboard.campaign_history.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No simulation runs yet.</p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b text-muted-foreground">
                          <th className="py-2 pr-3">Campaign</th>
                          <th className="py-2 pr-3">Status</th>
                          <th className="py-2 pr-3">Decision</th>
                          <th className="py-2 pr-3">Tx</th>
                          <th className="py-2">Inv Fail</th>
                        </tr>
                      </thead>
                      <tbody>
                        {dashboard.campaign_history.map((item) => (
                          <tr key={item.simulation_run_id} className="border-b last:border-0">
                            <td className="py-2 pr-3 font-medium">{item.campaign_name}</td>
                            <td className="py-2 pr-3">{item.status}</td>
                            <td className="py-2 pr-3">
                              <Badge variant={getDecisionBadgeVariant(item.readiness_decision)}>
                                {item.readiness_decision ?? "UNASSESSED"}
                              </Badge>
                            </td>
                            <td className="py-2 pr-3">{item.transaction_count}</td>
                            <td className="py-2">{item.invariant_failed_count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Trends Across Versions</CardTitle>
                <CardDescription>
                  Comparison grouped by campaign version and configuration version
                </CardDescription>
              </CardHeader>
              <CardContent>
                {dashboard.version_trends.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    Version comparison trends appear once simulation runs complete.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b text-muted-foreground">
                          <th className="py-2 pr-3">Campaign Ver</th>
                          <th className="py-2 pr-3">Config Ver</th>
                          <th className="py-2 pr-3">Runs</th>
                          <th className="py-2 pr-3">Open Findings</th>
                          <th className="py-2">Latest</th>
                        </tr>
                      </thead>
                      <tbody>
                        {dashboard.version_trends.map((trend) => (
                          <tr
                            key={`${trend.campaign_version_id}-${trend.business_configuration_version_id}`}
                            className="border-b last:border-0"
                          >
                            <td className="py-2 pr-3 font-mono">
                              {trend.campaign_version_id.slice(0, 8)}
                            </td>
                            <td className="py-2 pr-3 font-mono">
                              {trend.business_configuration_version_id.slice(0, 8)}
                            </td>
                            <td className="py-2 pr-3">{trend.run_count}</td>
                            <td className="py-2 pr-3">{trend.open_findings}</td>
                            <td className="py-2">
                              <Badge variant={getDecisionBadgeVariant(trend.latest_decision)}>
                                {trend.latest_decision ?? "UNASSESSED"}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Generate 11-Section Simulation Report</CardTitle>
          <CardDescription>
            Builds a deterministic, immutable verification report strictly from stored simulation
            evidence, findings, traces, and readiness outcomes.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="report-run-select">Simulation Run</Label>
            <Select
              id="report-run-select"
              value={effectiveRunId}
              onChange={(e) => setSelectedRunId(e.target.value)}
              disabled={runs.length === 0}
            >
              {runs.length === 0 ? (
                <option value="">No simulation runs available</option>
              ) : (
                runs.map((run) => (
                  <option key={run.id} value={run.id}>
                    {run.id.slice(0, 8)} — {run.status} ({run.transaction_count} tx)
                  </option>
                ))
              )}
            </Select>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="report-title-input">Report Title (optional)</Label>
            <Input
              id="report-title-input"
              value={reportTitle}
              onChange={(e) => setReportTitle(e.target.value)}
              placeholder="Pre-Launch Holiday Readiness Report"
            />
          </div>

          <div className="flex items-end">
            <Button
              type="button"
              disabled={!canWriteReport || !effectiveRunId || generateMutation.isPending}
              onClick={() => generateMutation.mutate()}
            >
              {generateMutation.isPending ? "Generating..." : "Generate Report"}
            </Button>
          </div>
        </CardContent>
      </Card>

      {reports.length === 0 ? (
        <EmptyState
          title="No simulation reports generated yet"
          description="Select a completed simulation run above to build a full 11-section verification report and export PDF or CSV artifacts."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-4">
            <CardHeader>
              <CardTitle className="text-base">Stored Reports ({reports.length})</CardTitle>
              <CardDescription>Select a report to inspect or export</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              {reports.map((rep) => {
                const isSelected = rep.id === effectiveReportId;
                return (
                  <button
                    key={rep.id}
                    type="button"
                    onClick={() => setSelectedReportId(rep.id)}
                    className={`w-full rounded-md border p-3 text-left text-xs transition-colors ${
                      isSelected ? "border-primary bg-muted/50" : "hover:bg-muted/30"
                    }`}
                  >
                    <div className="font-semibold">{rep.title}</div>
                    <div className="mt-1 text-muted-foreground">
                      Hash: <span className="font-mono">{rep.report_hash.slice(0, 12)}</span>
                    </div>
                  </button>
                );
              })}
            </CardContent>
          </Card>

          <Card className="lg:col-span-8">
            <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <CardTitle className="text-base">{detail?.title ?? "Report Viewer"}</CardTitle>
                <CardDescription>
                  {detail ? (
                    <>
                      Report Hash:{" "}
                      <span className="font-mono">{detail.report_hash.slice(0, 16)}</span>
                    </>
                  ) : (
                    "Loading report details..."
                  )}
                </CardDescription>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={!canExportReport || !detail || exportMutation.isPending}
                  onClick={() => exportMutation.mutate("pdf")}
                >
                  Export PDF
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={!canExportReport || !detail || exportMutation.isPending}
                  onClick={() => exportMutation.mutate("csv")}
                >
                  Export CSV
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-5 text-sm">
              {reportDetailQuery.isLoading ? (
                <LoadingState label="Loading 11-section report payload..." />
              ) : reportDetailQuery.isError ? (
                <ErrorState
                  title="Unable to load report detail"
                  message={formatErrorMessage(reportDetailQuery.error)}
                  onRetry={() => void reportDetailQuery.refetch()}
                />
              ) : detail && payload ? (
                <>
                  {detail.artifacts.length > 0 ? (
                    <div className="rounded-md border p-3">
                      <div className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        Exported Artifacts
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {detail.artifacts.map((art) => (
                          <Button
                            key={art.id}
                            type="button"
                            size="sm"
                            variant="secondary"
                            disabled={!canExportReport || downloadExistingMutation.isPending}
                            onClick={() => downloadExistingMutation.mutate(art)}
                          >
                            Download {art.format.toUpperCase()} ({art.filename})
                          </Button>
                        ))}
                      </div>
                    </div>
                  ) : null}

                  <section className="space-y-1">
                    <h3 className="font-semibold">1. Executive Summary</h3>
                    <p className="text-muted-foreground">{payload.executive_summary.verdict}</p>
                    <p className="text-xs text-muted-foreground">
                      Campaign: {payload.executive_summary.campaign_name} | Status:{" "}
                      {payload.executive_summary.run_status} | Journeys:{" "}
                      {payload.executive_summary.completed_journeys}/
                      {payload.executive_summary.total_journeys} | Transactions:{" "}
                      {payload.executive_summary.transaction_count} | Findings:{" "}
                      {payload.executive_summary.finding_count}
                    </p>
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">2. Readiness Decision &amp; Explanation</h3>
                    <div className="flex items-center gap-2">
                      <Badge variant={getDecisionBadgeVariant(payload.readiness_decision.decision)}>
                        {payload.readiness_decision.decision}
                      </Badge>
                      <span className="text-xs text-muted-foreground">
                        Policy {payload.readiness_decision.policy_version} | Blocking Findings:{" "}
                        {payload.readiness_decision.blocking_finding_ids.length}
                      </span>
                    </div>
                    {payload.readiness_decision.inconclusive_reasons.length > 0 ? (
                      <ul className="list-disc pl-5 text-xs text-muted-foreground">
                        {payload.readiness_decision.inconclusive_reasons.map((reason) => (
                          <li key={reason}>{reason}</li>
                        ))}
                      </ul>
                    ) : null}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">3. Snapshot &amp; Configuration Versions</h3>
                    <div className="text-xs text-muted-foreground">
                      Snapshot: {payload.snapshot_and_configuration_versions.snapshot_name} (
                      {payload.snapshot_and_configuration_versions.snapshot_status}) | Config v
                      {payload.snapshot_and_configuration_versions.business_configuration_version_number}{" "}
                      | Campaign v
                      {payload.snapshot_and_configuration_versions.campaign_version_number} | Seed{" "}
                      {payload.snapshot_and_configuration_versions.seed}
                    </div>
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">4. Test Coverage &amp; Limitations</h3>
                    <div className="text-xs text-muted-foreground">
                      Invariants evaluated:{" "}
                      {payload.test_coverage_and_limitations.invariant_results?.length ?? 0}
                    </div>
                    {payload.test_coverage_and_limitations.limitations.length > 0 ? (
                      <ul className="list-disc pl-5 text-xs text-muted-foreground">
                        {payload.test_coverage_and_limitations.limitations.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        No simulation coverage limitations recorded.
                      </p>
                    )}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">
                      5. Scenario Execution Results ({payload.scenario_execution_results.length})
                    </h3>
                    {payload.scenario_execution_results.length === 0 ? (
                      <p className="text-xs text-muted-foreground">
                        No scenario actors recorded.
                      </p>
                    ) : (
                      <ul className="space-y-1 text-xs text-muted-foreground">
                        {payload.scenario_execution_results.map((actor) => (
                          <li key={actor.actor_id}>
                            {actor.actor_key} ({actor.channel_type}) — {actor.status} (
                            {actor.steps_completed}/{actor.total_steps} steps)
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">
                      6. Confirmed Findings ({payload.confirmed_findings.length})
                    </h3>
                    {payload.confirmed_findings.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No confirmed findings.</p>
                    ) : (
                      <ul className="space-y-1 text-xs text-muted-foreground">
                        {payload.confirmed_findings.map((finding) => (
                          <li key={finding.id}>
                            [{finding.severity}] {finding.invariant_id}: {finding.title} (
                            {finding.finding_status}, {finding.novelty_label})
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">
                      7. Evidence &amp; Transaction Traces (
                      {payload.evidence_and_transaction_traces.length})
                    </h3>
                    <div className="text-xs text-muted-foreground">
                      {payload.evidence_and_transaction_traces.length === 0
                        ? "No transaction traces persisted for this run."
                        : payload.evidence_and_transaction_traces
                            .slice(0, 8)
                            .map((tr) => `${tr.actor_key}:${tr.command_name}[${tr.result_status}]`)
                            .join(" • ")}
                    </div>
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">
                      8. AI-Assisted Root-Cause Explanations (
                      {payload.ai_root_cause_explanations.length})
                    </h3>
                    {payload.ai_root_cause_explanations.length === 0 ? (
                      <p className="text-xs text-muted-foreground">
                        No AI explanations generated for findings in this run.
                      </p>
                    ) : (
                      <ul className="space-y-1 text-xs text-muted-foreground">
                        {payload.ai_root_cause_explanations.map((item) => (
                          <li key={item.finding_id}>
                            {item.invariant_id}: {item.summary} ({item.provider}/{item.model_name})
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">9. Estimated Exposure with Assumptions</h3>
                    <p className="text-xs text-muted-foreground">
                      {payload.estimated_exposure_with_assumptions.currency}{" "}
                      {payload.estimated_exposure_with_assumptions.total_estimated_exposure} —{" "}
                      {payload.estimated_exposure_with_assumptions.disclaimer} (
                      {payload.estimated_exposure_with_assumptions.time_horizon})
                    </p>
                    {payload.estimated_exposure_with_assumptions.assumptions.length > 0 ? (
                      <ul className="list-disc pl-5 text-xs text-muted-foreground">
                        {payload.estimated_exposure_with_assumptions.assumptions.map((a) => (
                          <li key={a}>{a}</li>
                        ))}
                      </ul>
                    ) : null}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">10. Recommended Corrective Actions</h3>
                    {payload.recommended_corrective_actions.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No corrective actions listed.</p>
                    ) : (
                      <ul className="list-disc pl-5 text-xs text-muted-foreground">
                        {payload.recommended_corrective_actions.map((action) => (
                          <li key={action}>{action}</li>
                        ))}
                      </ul>
                    )}
                  </section>

                  <section className="space-y-1">
                    <h3 className="font-semibold">
                      11. Retest History ({payload.retest_history.length})
                    </h3>
                    {payload.retest_history.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No retest events recorded.</p>
                    ) : (
                      <ul className="space-y-1 text-xs text-muted-foreground">
                        {payload.retest_history.map((entry) => (
                          <li key={entry.id}>
                            {entry.event_type}: {entry.previous_status ?? "none"} →{" "}
                            {entry.new_status ?? "none"} {entry.note ? `(${entry.note})` : ""}
                          </li>
                        ))}
                      </ul>
                    )}
                  </section>
                </>
              ) : null}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
