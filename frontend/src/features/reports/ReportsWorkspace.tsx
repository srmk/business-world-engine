import { useQuery } from "@tanstack/react-query";
import { FileCheck2 } from "lucide-react";
import { Link, useLocation } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/services/apiClient";
import { fetchSimulationResults, fetchSimulations } from "@/services/simulationService";

function requestedSimulationId(state: unknown): string | null {
  if (
    typeof state === "object" &&
    state !== null &&
    "simulationId" in state &&
    typeof state.simulationId === "string"
  ) {
    return state.simulationId;
  }
  return null;
}

function verdictVariant(verdict: string) {
  if (verdict.toUpperCase() === "READY") return "success";
  if (verdict.toUpperCase() === "BLOCKED") return "destructive";
  return "warning";
}

export function ReportsWorkspace() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const location = useLocation();
  const simulationsQuery = useQuery({
    queryKey: ["simulations"],
    queryFn: fetchSimulations,
    enabled: isDemo,
  });
  const selectedSimulationId =
    requestedSimulationId(location.state) ?? simulationsQuery.data?.[0]?.id ?? null;
  const reportQuery = useQuery({
    queryKey: ["simulation-results", selectedSimulationId],
    queryFn: () => {
      if (!selectedSimulationId) {
        throw new Error("Select a simulation to view its report.");
      }
      return fetchSimulationResults(selectedSimulationId);
    },
    enabled: isDemo && Boolean(selectedSimulationId),
  });
  const selectedSimulation = simulationsQuery.data?.find(
    (simulation) => simulation.id === selectedSimulationId
  );

  if (!isDemo) {
    return (
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Launch Verdict &amp; Evidence Reports</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Deterministic results and evidence for completed simulation runs.
          </p>
        </div>
        <Alert variant="warning">
          <AlertTitle>Reports are not available for this retailer yet</AlertTitle>
          <AlertDescription>
            The current simulation and report APIs expose UrbanStyle demo records and are not
            retailer-scoped. No demo results are shown for this account.
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Launch Verdict &amp; Evidence Reports</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Deterministic simulation outcomes. Financial exposure is an estimate, not realized loss.
        </p>
      </div>

      {simulationsQuery.isLoading ? (
        <LoadingState label="Loading UrbanStyle simulation reports" />
      ) : simulationsQuery.error ? (
        <ErrorState
          title="Unable to load simulation runs"
          message={simulationsQuery.error.message}
          correlationId={
            simulationsQuery.error instanceof ApiError
              ? simulationsQuery.error.correlationId
              : null
          }
          onRetry={() => void simulationsQuery.refetch()}
        />
      ) : !simulationsQuery.data?.length ? (
        <EmptyState
          title="No simulation reports yet"
          description="Run the UrbanStyle demo to create a report with verified findings and a deterministic verdict."
          action={
            <Link className={buttonVariants()} to="/simulations">
              Run a demo simulation
            </Link>
          }
        />
      ) : reportQuery.isLoading ? (
        <LoadingState label="Loading selected simulation report" />
      ) : reportQuery.error ? (
        <ErrorState
          title="Unable to load simulation report"
          message={reportQuery.error.message}
          correlationId={
            reportQuery.error instanceof ApiError ? reportQuery.error.correlationId : null
          }
          onRetry={() => void reportQuery.refetch()}
        />
      ) : reportQuery.data ? (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <FileCheck2 className="h-4 w-4 text-primary" />
                    {selectedSimulation?.name ?? "Simulation report"}
                  </CardTitle>
                  <CardDescription className="mt-1">
                    Generated {new Date(reportQuery.data.generated_at).toLocaleString()}
                    {" · "}Policy {reportQuery.data.policy_version}
                  </CardDescription>
                </div>
                <Badge variant={verdictVariant(reportQuery.data.final_verdict)}>
                  {reportQuery.data.verdict_label}
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm">{reportQuery.data.verdict_reasons.join(" ")}</p>
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {[
                  ["Shoppers completed", `${reportQuery.data.completed_shoppers} / ${reportQuery.data.total_shoppers}`],
                  ["Findings", reportQuery.data.findings_count],
                  ["Critical findings", reportQuery.data.critical_findings_count],
                  ["High findings", reportQuery.data.high_findings_count],
                ].map(([label, value]) => (
                  <div key={label} className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground">{label}</p>
                    <p className="mt-1 text-lg font-semibold">{value}</p>
                  </div>
                ))}
              </div>
              <div className="rounded-md border border-amber-200 bg-amber-50 p-3">
                <p className="text-sm font-medium">Estimated exposure (INR)</p>
                <p className="mt-1 text-xl font-semibold">
                  ₹{reportQuery.data.total_estimated_exposure_inr}
                </p>
                <p className="mt-1 text-xs text-amber-900">
                  {reportQuery.data.is_exposure_estimate
                    ? "This is an estimate based on documented assumptions, not realized loss."
                    : "This figure is not marked as an estimate by the report contract."}
                </p>
              </div>
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Verification checks</CardTitle>
                <CardDescription>Deterministic checks recorded for this run.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div>
                  <p className="mb-1 text-sm font-medium">Passed</p>
                  {reportQuery.data.passed_checks.length ? (
                    <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                      {reportQuery.data.passed_checks.map((check) => <li key={check}>{check}</li>)}
                    </ul>
                  ) : <p className="text-sm text-muted-foreground">No checks passed.</p>}
                </div>
                <div>
                  <p className="mb-1 text-sm font-medium">Failed</p>
                  {reportQuery.data.failed_checks.length ? (
                    <ul className="list-disc space-y-1 pl-5 text-sm text-muted-foreground">
                      {reportQuery.data.failed_checks.map((check) => <li key={check}>{check}</li>)}
                    </ul>
                  ) : <p className="text-sm text-muted-foreground">No checks failed.</p>}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Simulation activity</CardTitle>
                <CardDescription>Counts returned with the persisted report.</CardDescription>
              </CardHeader>
              <CardContent className="grid grid-cols-2 gap-3 text-sm">
                <p>Total events <strong className="float-right">{reportQuery.data.total_events}</strong></p>
                <p>Orders <strong className="float-right">{reportQuery.data.total_orders}</strong></p>
                <p>Returns <strong className="float-right">{reportQuery.data.total_returns}</strong></p>
                <p>Refunds <strong className="float-right">{reportQuery.data.total_refunds}</strong></p>
                <p className="col-span-2">
                  Channels: {reportQuery.data.channels_covered.join(", ") || "None recorded"}
                </p>
              </CardContent>
            </Card>
          </div>

          {reportQuery.data.findings.length ? (
            <Card>
              <CardHeader>
                <CardTitle>Verified findings</CardTitle>
                <CardDescription>Finding evidence remains tied to this simulation run.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {reportQuery.data.findings.map((finding) => (
                  <div key={finding.id} className="rounded-md border p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium">{finding.title}</p>
                      <div className="flex gap-2">
                        <Badge variant={finding.severity.toLowerCase() === "critical" ? "destructive" : "outline"}>
                          {finding.severity}
                        </Badge>
                        <Badge variant="outline">{finding.status}</Badge>
                      </div>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">{finding.description}</p>
                  </div>
                ))}
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}

      {simulationsQuery.data?.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Available reports</CardTitle>
            <CardDescription>Select a run to review its persisted verdict and evidence.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            {simulationsQuery.data.map((simulation) => (
              <Link
                key={simulation.id}
                className={buttonVariants({
                  size: "sm",
                  variant: simulation.id === selectedSimulationId ? "default" : "outline",
                })}
                to="/reports"
                state={{ simulationId: simulation.id }}
              >
                {simulation.name}
              </Link>
            ))}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
