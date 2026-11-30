import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ChangeEvent, type FormEvent, useEffect, useState } from "react";

import { ApiError } from "@/api/client";
import {
  createIntegration,
  createSnapshot,
  executeImport,
  fetchCanonicalSchemas,
  fetchDataQuality,
  fetchIntegrations,
  fetchMappings,
  fetchSnapshots,
  fetchSyncRunDetail,
  fetchSyncRuns,
  saveMapping,
  testIntegration,
  uploadIntegrationFile,
} from "@/api/integrations";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { CanonicalDomain, SourceType, UploadPreview } from "@/types/api";

const SOURCE_OPTIONS: Array<{ value: SourceType; label: string }> = [
  { value: "csv_file", label: "CSV File Import (Supported)" },
  { value: "excel_file", label: "Excel .xlsx Import (Supported)" },
  { value: "json_file", label: "JSON File Import (Supported)" },
  { value: "rest_api", label: "REST API (Adapter Stub — Requires Credentials)" },
  { value: "ecommerce", label: "E-Commerce Connector (Adapter Stub)" },
  { value: "pos", label: "POS Connector (Adapter Stub)" },
  { value: "erp", label: "ERP Connector (Adapter Stub)" },
];

const DOMAIN_OPTIONS: CanonicalDomain[] = [
  "products",
  "product_variants",
  "inventory",
  "prices",
  "promotions",
  "coupons",
  "orders",
  "returns",
  "refunds",
  "loyalty_accounts",
  "loyalty_entries",
];

export function IntegrationsPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWriteIntegrations = hasPermission("integrations:write");
  const canWriteSnapshots = hasPermission("snapshots:write");

  const [sourceName, setSourceName] = useState("");
  const [sourceType, setSourceType] = useState<SourceType>("csv_file");
  const [canonicalDomain, setCanonicalDomain] = useState<CanonicalDomain>("products");
  const [selectedConnectionId, setSelectedConnectionId] = useState<string>("");
  const [uploadPreview, setUploadPreview] = useState<UploadPreview | null>(null);
  const [mappingDraft, setMappingDraft] = useState<Record<string, string>>({});
  const [selectedSyncRunId, setSelectedSyncRunId] = useState<string>("");
  const [snapshotName, setSnapshotName] = useState("");

  const integrationsQuery = useQuery({
    queryKey: ["integrations", "list", activeTenant?.id],
    queryFn: fetchIntegrations,
  });
  const schemasQuery = useQuery({
    queryKey: ["canonical", "schemas"],
    queryFn: fetchCanonicalSchemas,
  });
  const qualityQuery = useQuery({
    queryKey: ["canonical", "quality", activeTenant?.id],
    queryFn: fetchDataQuality,
  });
  const snapshotsQuery = useQuery({
    queryKey: ["canonical", "snapshots", activeTenant?.id],
    queryFn: fetchSnapshots,
  });

  const selectedConnection = (integrationsQuery.data ?? []).find(
    (c) => c.id === selectedConnectionId
  );

  const mappingsQuery = useQuery({
    queryKey: ["integrations", "mappings", selectedConnectionId],
    queryFn: () => fetchMappings(selectedConnectionId),
    enabled: Boolean(selectedConnectionId),
  });

  const syncRunsQuery = useQuery({
    queryKey: ["integrations", "sync-runs", selectedConnectionId],
    queryFn: () => fetchSyncRuns(selectedConnectionId),
    enabled: Boolean(selectedConnectionId),
  });

  const syncDetailQuery = useQuery({
    queryKey: ["integrations", "sync-detail", selectedSyncRunId],
    queryFn: () => fetchSyncRunDetail(selectedSyncRunId),
    enabled: Boolean(selectedSyncRunId),
  });

  useEffect(() => {
    const items = integrationsQuery.data ?? [];
    if (!selectedConnectionId && items.length > 0) {
      setSelectedConnectionId(items[0].id);
    }
  }, [integrationsQuery.data, selectedConnectionId]);

  useEffect(() => {
    const active = mappingsQuery.data?.find((m) => m.is_active);
    if (active && !uploadPreview) {
      setMappingDraft(active.mapping_rules);
    }
  }, [mappingsQuery.data, uploadPreview]);

  const createConnMutation = useMutation({
    mutationFn: createIntegration,
    onSuccess: (created) => {
      setSourceName("");
      setSelectedConnectionId(created.id);
      setUploadPreview(null);
      setMappingDraft({});
      void queryClient.invalidateQueries({ queryKey: ["integrations", "list"] });
    },
  });

  const testConnMutation = useMutation({
    mutationFn: testIntegration,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["integrations", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["canonical", "quality"] });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: ({ connId, file }: { connId: string; file: File }) =>
      uploadIntegrationFile(connId, file),
    onSuccess: (preview) => {
      setUploadPreview(preview);
      setMappingDraft(preview.suggested_mapping);
      setSelectedSyncRunId(preview.sync_run_id);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "sync-runs"] });
    },
  });

  const saveMappingMutation = useMutation({
    mutationFn: ({ connId, rules }: { connId: string; rules: Record<string, string> }) =>
      saveMapping(connId, rules),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["integrations", "mappings"] });
    },
  });

  const executeImportMutation = useMutation({
    mutationFn: ({ connId, syncRunId }: { connId: string; syncRunId: string }) =>
      executeImport(connId, syncRunId),
    onSuccess: (detail) => {
      setSelectedSyncRunId(detail.id);
      void queryClient.invalidateQueries({ queryKey: ["integrations", "sync-runs"] });
      void queryClient.invalidateQueries({ queryKey: ["integrations", "sync-detail", detail.id] });
      void queryClient.invalidateQueries({ queryKey: ["integrations", "list"] });
      void queryClient.invalidateQueries({ queryKey: ["canonical", "quality"] });
    },
  });

  const createSnapshotMutation = useMutation({
    mutationFn: createSnapshot,
    onSuccess: () => {
      setSnapshotName("");
      void queryClient.invalidateQueries({ queryKey: ["canonical", "snapshots"] });
    },
  });

  if (integrationsQuery.isLoading || schemasQuery.isLoading) {
    return <LoadingState label="Loading Integration Center" />;
  }

  const loadError = integrationsQuery.error ?? schemasQuery.error;
  if (loadError) {
    return (
      <ErrorState
        title="Unable to load Integration Center"
        message={loadError instanceof Error ? loadError.message : "Failed to load integrations."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => void integrationsQuery.refetch()}
      />
    );
  }

  const connections = integrationsQuery.data ?? [];
  const activeSchema = (schemasQuery.data ?? []).find(
    (s) => s.domain === selectedConnection?.canonical_domain
  );

  const handleCreateSource = (e: FormEvent) => {
    e.preventDefault();
    createConnMutation.mutate({
      name: sourceName,
      source_type: sourceType,
      canonical_domain: canonicalDomain,
    });
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file && selectedConnectionId) {
      uploadMutation.mutate({ connId: selectedConnectionId, file });
    }
  };

  const handleSaveMapping = (e: FormEvent) => {
    e.preventDefault();
    if (selectedConnectionId) {
      saveMappingMutation.mutate({ connId: selectedConnectionId, rules: mappingDraft });
    }
  };

  const handleCreateSnapshot = (e: FormEvent) => {
    e.preventDefault();
    if (snapshotName.trim()) {
      createSnapshotMutation.mutate(snapshotName.trim());
    }
  };

  const actionError =
    createConnMutation.error ??
    testConnMutation.error ??
    uploadMutation.error ??
    saveMappingMutation.error ??
    executeImportMutation.error ??
    createSnapshotMutation.error;

  const quality = qualityQuery.data;
  const snapshots = snapshotsQuery.data ?? [];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Integration Center & Canonical Data</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Register retail data sources, validate CSV/Excel/JSON imports, map canonical fields, and
          freeze immutable Digital Twin snapshots.
        </p>
      </div>

      {actionError ? (
        <ErrorState
          title="Integration action failed"
          message={actionError instanceof Error ? actionError.message : "Operation failed."}
          correlationId={actionError instanceof ApiError ? actionError.correlationId : null}
        />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>1. Data Sources</CardTitle>
            <CardDescription>
              Connection health is tracked separately from dataset completeness.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {connections.length === 0 ? (
              <EmptyState
                title="No integration sources registered"
                description="Register a CSV, Excel, or JSON import source to begin ingesting retail data."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {connections.map((conn) => (
                  <div
                    key={conn.id}
                    className={`flex flex-wrap items-center justify-between gap-2 p-3 text-sm ${
                      conn.id === selectedConnectionId ? "bg-primary/5" : ""
                    }`}
                  >
                    <button
                      type="button"
                      className="text-left"
                      onClick={() => {
                        setSelectedConnectionId(conn.id);
                        setUploadPreview(null);
                        setSelectedSyncRunId("");
                      }}
                    >
                      <p className="font-medium">{conn.name}</p>
                      <p className="text-xs text-muted-foreground">
                        {conn.source_type} • domain: <span className="font-mono">{conn.canonical_domain}</span>
                      </p>
                    </button>
                    <div className="flex items-center gap-2">
                      <Badge
                        variant={
                          conn.connection_health === "healthy"
                            ? "success"
                            : conn.connection_health === "unconfigured"
                              ? "warning"
                              : "secondary"
                        }
                      >
                        {conn.connection_health}
                      </Badge>
                      {canWriteIntegrations ? (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => testConnMutation.mutate(conn.id)}
                        >
                          Test
                        </Button>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            )}

            {testConnMutation.data ? (
              <Alert variant={testConnMutation.data.ok ? "default" : "warning"}>
                <AlertTitle>Connection Test: {testConnMutation.data.connection_health}</AlertTitle>
                <AlertDescription>{testConnMutation.data.message}</AlertDescription>
              </Alert>
            ) : null}

            {canWriteIntegrations ? (
              <form onSubmit={handleCreateSource} className="space-y-3 border-t pt-4">
                <p className="text-sm font-medium">Register Source</p>
                <div className="grid gap-2">
                  <Input
                    required
                    placeholder="Source Name (e.g. Catalog CSV)"
                    value={sourceName}
                    onChange={(e) => setSourceName(e.target.value)}
                  />
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Select
                      aria-label="Source Type"
                      value={sourceType}
                      onChange={(e) => setSourceType(e.target.value as SourceType)}
                    >
                      {SOURCE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </Select>
                    <Select
                      aria-label="Canonical Domain"
                      value={canonicalDomain}
                      onChange={(e) => setCanonicalDomain(e.target.value as CanonicalDomain)}
                    >
                      {DOMAIN_OPTIONS.map((dom) => (
                        <option key={dom} value={dom}>
                          {dom}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>
                <Button type="submit" size="sm" disabled={createConnMutation.isPending}>
                  {createConnMutation.isPending ? "Registering..." : "Register Source"}
                </Button>
              </form>
            ) : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>2. Upload, Preview & Field Mapping</CardTitle>
            <CardDescription>
              {selectedConnection
                ? `Active source: ${selectedConnection.name} (${selectedConnection.canonical_domain})`
                : "Select a registered source on the left."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selectedConnection ? (
              <EmptyState
                title="No source selected"
                description="Register or select a file import source to upload and map fields."
              />
            ) : (
              <>
                {canWriteIntegrations ? (
                  <div className="space-y-1.5">
                    <Label htmlFor="import-file-upload">Upload Source File (.csv, .xlsx, .json)</Label>
                    <Input
                      id="import-file-upload"
                      type="file"
                      accept=".csv,.xlsx,.json"
                      onChange={handleFileChange}
                      disabled={uploadMutation.isPending}
                    />
                  </div>
                ) : null}

                {uploadPreview ? (
                  <div className="rounded-md border bg-muted/30 p-3 text-xs">
                    <p className="font-semibold">
                      Uploaded: {uploadPreview.source_filename} ({uploadPreview.total_rows} row(s))
                    </p>
                    <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                      SHA-256: {uploadPreview.file_sha256.slice(0, 24)}...
                    </p>
                  </div>
                ) : null}

                {activeSchema ? (
                  <form onSubmit={handleSaveMapping} className="space-y-3">
                    <p className="text-sm font-medium">
                      Canonical Mapping ({activeSchema.domain} v{activeSchema.schema_version})
                    </p>
                    <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
                      {activeSchema.fields.map((field) => (
                        <div
                          key={field.name}
                          className="grid grid-cols-2 items-center gap-2 text-xs"
                        >
                          <label className="font-mono">
                            {field.name}
                            {field.required ? <span className="text-destructive"> *</span> : null}
                          </label>
                          <Input
                            disabled={!canWriteIntegrations}
                            placeholder={`Source column for ${field.name}`}
                            value={mappingDraft[field.name] ?? ""}
                            onChange={(e) =>
                              setMappingDraft((prev) => ({
                                ...prev,
                                [field.name]: e.target.value,
                              }))
                            }
                          />
                        </div>
                      ))}
                    </div>
                    {canWriteIntegrations ? (
                      <div className="flex flex-wrap gap-2">
                        <Button
                          type="submit"
                          variant="outline"
                          size="sm"
                          disabled={saveMappingMutation.isPending}
                        >
                          {saveMappingMutation.isPending ? "Saving..." : "Save Mapping Version"}
                        </Button>
                        {uploadPreview ? (
                          <Button
                            type="button"
                            size="sm"
                            disabled={executeImportMutation.isPending}
                            onClick={() =>
                              executeImportMutation.mutate({
                                connId: selectedConnection.id,
                                syncRunId: uploadPreview.sync_run_id,
                              })
                            }
                          >
                            {executeImportMutation.isPending ? "Importing..." : "Execute Import"}
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </form>
                ) : null}
              </>
            )}
          </CardContent>
        </Card>
      </div>

      {selectedConnection ? (
        <Card>
          <CardHeader>
            <CardTitle>3. Import History & Validation Errors</CardTitle>
            <CardDescription>
              Every sync preserves mapping version, file hash, progress, and rejected rows.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {(syncRunsQuery.data ?? []).length === 0 ? (
              <EmptyState
                title="No import runs yet"
                description="Upload a file above to create the first sync run."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {(syncRunsQuery.data ?? []).map((run) => (
                  <div
                    key={run.id}
                    className="flex flex-wrap items-center justify-between gap-3 p-3 text-sm"
                  >
                    <div>
                      <p className="font-medium">{run.source_filename ?? "Uploaded dataset"}</p>
                      <p className="text-xs text-muted-foreground">
                        Accepted: {run.accepted_rows} • Rejected: {run.rejected_rows} • Progress:{" "}
                        {run.progress_percent}% • Mapping v{run.mapping_version ?? "-"}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge
                        variant={
                          run.status === "completed"
                            ? "success"
                            : run.status === "completed_with_errors"
                              ? "warning"
                              : run.status === "failed"
                                ? "destructive"
                                : "secondary"
                        }
                      >
                        {run.status}
                      </Badge>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setSelectedSyncRunId(run.id)}
                      >
                        Inspect
                      </Button>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {syncDetailQuery.data && syncDetailQuery.data.errors.length > 0 ? (
              <div className="space-y-2 rounded-md border border-destructive/40 bg-red-50/50 p-4">
                <p className="text-sm font-semibold text-destructive">
                  Rejected Rows ({syncDetailQuery.data.errors.length})
                </p>
                <div className="max-h-48 space-y-1 overflow-y-auto text-xs">
                  {syncDetailQuery.data.errors.map((err) => (
                    <div key={err.id} className="font-mono">
                      Row {err.row_number} [{err.error_code}]{" "}
                      {err.field_name ? `(${err.field_name}) ` : ""}: {err.message}
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>4. Canonical Data Quality & Consistency</CardTitle>
            <CardDescription>
              Separated freshness, completeness, referential integrity, and temporal checks.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            {quality ? (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground">Field Completeness</p>
                    <p className="text-lg font-bold">{quality.required_field_completeness_pct}%</p>
                  </div>
                  <div className="rounded-md border p-3">
                    <p className="text-xs text-muted-foreground">Record Rejection Rate</p>
                    <p className="text-lg font-bold">{quality.record_rejection_rate_pct}%</p>
                  </div>
                </div>

                {quality.temporal_warnings.map((warn) => (
                  <Alert key={warn.code} variant="warning">
                    <AlertTitle>{warn.code}</AlertTitle>
                    <AlertDescription>{warn.message}</AlertDescription>
                  </Alert>
                ))}

                {quality.referential_integrity_issues.map((issue) => (
                  <Alert key={issue.code} variant="destructive">
                    <AlertTitle>{issue.code}</AlertTitle>
                    <AlertDescription>{issue.message}</AlertDescription>
                  </Alert>
                ))}

                <div className="grid grid-cols-2 gap-2 text-xs">
                  {Object.entries(quality.domain_coverage).map(([domain, count]) => (
                    <div
                      key={domain}
                      className="flex items-center justify-between rounded border px-2.5 py-1.5"
                    >
                      <span className="font-mono">{domain}</span>
                      <Badge variant={count > 0 ? "success" : "secondary"}>{count}</Badge>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <LoadingState label="Evaluating data quality" />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>5. Immutable Digital Twin Snapshots</CardTitle>
            <CardDescription>
              Freeze canonical state with SHA-256 content hashes for reproducible simulations.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {canWriteSnapshots ? (
              <form onSubmit={handleCreateSnapshot} className="flex gap-2">
                <Input
                  required
                  placeholder="Snapshot name (e.g. Black Friday Baseline)"
                  value={snapshotName}
                  onChange={(e) => setSnapshotName(e.target.value)}
                />
                <Button type="submit" size="sm" disabled={createSnapshotMutation.isPending}>
                  {createSnapshotMutation.isPending ? "Creating..." : "Create Snapshot"}
                </Button>
              </form>
            ) : null}

            {snapshots.length === 0 ? (
              <EmptyState
                title="No snapshots created"
                description="Import canonical datasets and create an immutable snapshot."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {snapshots.map((snap) => (
                  <div key={snap.id} className="space-y-1 p-3 text-sm">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">{snap.name}</span>
                      <Badge
                        variant={
                          snap.status === "ready"
                            ? "success"
                            : snap.status === "stale_warning"
                              ? "warning"
                              : "secondary"
                        }
                      >
                        {snap.status}
                      </Badge>
                    </div>
                    <p className="font-mono text-[11px] text-muted-foreground">
                      Hash: {snap.content_hash.slice(0, 24)}... • Schema v
                      {snap.canonical_schema_version}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
