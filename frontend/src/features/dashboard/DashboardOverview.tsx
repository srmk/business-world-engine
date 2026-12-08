import { RefreshCw, ShieldCheck, Cpu, Database } from "lucide-react";

import { ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  useHealthQuery,
  usePlatformStatusQuery,
  useReadinessQuery,
} from "@/hooks/useSystemStatus";
import { ApiError } from "@/services/apiClient";
import { formatUtcTimestamp } from "@/utils/format";

export function DashboardOverview() {
  const healthQuery = useHealthQuery();
  const readinessQuery = useReadinessQuery();
  const platformQuery = usePlatformStatusQuery();

  const isLoading =
    healthQuery.isLoading || readinessQuery.isLoading || platformQuery.isLoading;
  const isFetching =
    healthQuery.isFetching || readinessQuery.isFetching || platformQuery.isFetching;
  const queryError = healthQuery.error ?? readinessQuery.error ?? platformQuery.error;

  const handleRefresh = () => {
    void healthQuery.refetch();
    void readinessQuery.refetch();
    void platformQuery.refetch();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Business World Engine — Platform Status
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Live modular monolith telemetry, SQLite WAL readiness, and server-side Gemini posture.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} disabled={isFetching}>
          <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
          Refresh Status
        </Button>
      </div>

      {isLoading ? (
        <LoadingState label="Checking backend health, SQLite readiness, and Gemini posture" />
      ) : queryError ? (
        <ErrorState
          title="Backend connection failed"
          message={
            queryError instanceof Error
              ? queryError.message
              : "Could not reach the FastAPI backend at /api/v1."
          }
          correlationId={queryError instanceof ApiError ? queryError.correlationId : null}
          onRetry={handleRefresh}
        />
      ) : healthQuery.data && readinessQuery.data && platformQuery.data ? (
        <div className="space-y-6">
          {readinessQuery.data.data.status === "not_ready" ? (
            <Alert variant="warning">
              <AlertTitle>Backend Running — Dependency Attention Required</AlertTitle>
              <AlertDescription>
                One or more backing checks reported unavailable or unconfigured.
              </AlertDescription>
            </Alert>
          ) : null}

          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <ShieldCheck className="h-4 w-4 text-primary" />
                    API Service
                  </CardTitle>
                  <Badge variant="success">{healthQuery.data.status.toUpperCase()}</Badge>
                </div>
                <CardDescription>{healthQuery.data.service}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Version</span>
                  <span className="font-mono">{healthQuery.data.version}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Environment</span>
                  <span className="font-mono">{healthQuery.data.environment}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Server Time</span>
                  <span className="font-mono text-xs">
                    {formatUtcTimestamp(healthQuery.data.timestamp)}
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Database className="h-4 w-4 text-primary" />
                    Persistence
                  </CardTitle>
                  <Badge
                    variant={
                      readinessQuery.data.data.checks.database?.status === "ok"
                        ? "success"
                        : "destructive"
                    }
                  >
                    {readinessQuery.data.data.checks.database?.status.toUpperCase() ?? "UNKNOWN"}
                  </Badge>
                </div>
                <CardDescription>
                  Dialect: {platformQuery.data.database_dialect.toUpperCase()}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Readiness</span>
                  <span className="font-mono">{readinessQuery.data.data.status}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Detail</span>
                  <span className="font-mono text-xs">
                    {readinessQuery.data.data.checks.database?.detail ?? "n/a"}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Latency</span>
                  <span className="font-mono text-xs">
                    {readinessQuery.data.data.checks.database?.latency_ms ?? 0} ms
                  </span>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="flex items-center gap-2 text-base">
                    <Cpu className="h-4 w-4 text-primary" />
                    Gemini Intelligence
                  </CardTitle>
                  <Badge
                    variant={
                      platformQuery.data.gemini.configured ? "success" : "warning"
                    }
                  >
                    {platformQuery.data.gemini.configured ? "KEY CONFIGURED" : "FALLBACK"}
                  </Badge>
                </div>
                <CardDescription>Server-side only (never exposed to React)</CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Active Mode</span>
                  <span className="font-mono text-xs">
                    {platformQuery.data.gemini.active_mode}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Model</span>
                  <span className="font-mono text-xs">{platformQuery.data.gemini.model}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Timeout</span>
                  <span className="font-mono text-xs">
                    {platformQuery.data.gemini.timeout_seconds}s
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Modular Monolith Domain Matrix</CardTitle>
              <CardDescription>
                Architecture modules verified by{" "}
                <code className="font-mono text-xs">/api/v1/system/status</code>
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {platformQuery.data.domains.map((mod) => (
                <div
                  key={mod.domain}
                  className="flex flex-col justify-between rounded-lg border p-3 text-sm"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-semibold">{mod.domain}</span>
                    <Badge variant={mod.status === "active" ? "success" : "secondary"}>
                      {mod.status}
                    </Badge>
                  </div>
                  <p className="mt-1.5 text-xs text-muted-foreground">{mod.description}</p>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
