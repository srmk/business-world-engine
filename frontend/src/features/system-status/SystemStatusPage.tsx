import { RefreshCw } from "lucide-react";

import { ApiError } from "@/api/client";
import { useHealthQuery, useReadinessQuery } from "@/api/health";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function SystemStatusPage() {
  const healthQuery = useHealthQuery();
  const readinessQuery = useReadinessQuery();

  const isLoading = healthQuery.isLoading || readinessQuery.isLoading;
  const isFetching = healthQuery.isFetching || readinessQuery.isFetching;
  const queryError = healthQuery.error ?? readinessQuery.error;

  const handleRefresh = () => {
    void healthQuery.refetch();
    void readinessQuery.refetch();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">System Foundation Status</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Live connectivity and readiness telemetry from the FastAPI backend (`/api/v1`).
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} disabled={isFetching}>
          <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
          Refresh Status
        </Button>
      </div>

      {isLoading ? (
        <LoadingState label="Checking backend health and readiness" />
      ) : queryError ? (
        <ErrorState
          title="Backend health check failed"
          message={
            queryError instanceof Error
              ? queryError.message
              : "Could not reach the backend API."
          }
          correlationId={queryError instanceof ApiError ? queryError.correlationId : null}
          onRetry={handleRefresh}
        />
      ) : healthQuery.data && readinessQuery.data ? (
        <div className="space-y-4">
          {readinessQuery.data.data.status === "not_ready" ? (
            <Alert variant="warning">
              <AlertTitle>Backend Running — Infrastructure Dependencies Unavailable</AlertTitle>
              <AlertDescription>
                The API process is healthy, but one or more backing services reported unavailable.
              </AlertDescription>
            </Alert>
          ) : null}

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>API Service</CardTitle>
                  <Badge variant="success">{healthQuery.data.status.toUpperCase()}</Badge>
                </div>
                <CardDescription>{healthQuery.data.service}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Version</span>
                  <span className="font-mono">{healthQuery.data.version}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Environment</span>
                  <span className="font-mono">{healthQuery.data.environment}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Server Time (UTC)</span>
                  <span className="font-mono text-xs">{healthQuery.data.timestamp}</span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle>Readiness Summary</CardTitle>
                  <Badge
                    variant={
                      readinessQuery.data.data.status === "ready" ? "success" : "destructive"
                    }
                  >
                    {readinessQuery.data.data.status.toUpperCase()}
                  </Badge>
                </div>
                <CardDescription>
                  HTTP {readinessQuery.data.httpStatus} from `/api/v1/health/ready`
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2 text-sm">
                {readinessQuery.data.correlationId ? (
                  <div className="flex justify-between gap-2">
                    <span className="text-muted-foreground">Correlation ID</span>
                    <span className="truncate font-mono text-xs">
                      {readinessQuery.data.correlationId}
                    </span>
                  </div>
                ) : null}
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Checked Components</span>
                  <span>{Object.keys(readinessQuery.data.data.checks).length}</span>
                </div>
              </CardContent>
            </Card>
          </div>

          {Object.keys(readinessQuery.data.data.checks).length === 0 ? (
            <EmptyState
              title="No dependency checks reported"
              description="The readiness endpoint returned no dependency check entries."
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Infrastructure Dependencies</CardTitle>
                <CardDescription>
                  Real-time connection verification for PostgreSQL and Redis.
                </CardDescription>
              </CardHeader>
              <CardContent className="divide-y">
                {Object.entries(readinessQuery.data.data.checks).map(([name, check]) => (
                  <div key={name} className="flex items-center justify-between py-3 first:pt-0 last:pb-0">
                    <div>
                      <p className="text-sm font-medium capitalize">{name}</p>
                      {check.detail ? (
                        <p className="text-xs text-muted-foreground">{check.detail}</p>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-3">
                      {check.latency_ms !== null ? (
                        <span className="font-mono text-xs text-muted-foreground">
                          {check.latency_ms} ms
                        </span>
                      ) : null}
                      <Badge variant={check.status === "ok" ? "success" : "destructive"}>
                        {check.status.toUpperCase()}
                      </Badge>
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </div>
      ) : null}
    </div>
  );
}
