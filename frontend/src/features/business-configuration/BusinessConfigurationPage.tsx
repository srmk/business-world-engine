import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";

import { ApiError } from "@/api/client";
import {
  compareConfigurationVersions,
  createCampaign,
  createConfiguration,
  createConfigurationVersion,
  fetchCampaigns,
  fetchConfigurationDetail,
  fetchConfigurations,
  publishCampaignVersion,
  publishConfigurationVersion,
  updateDraftConfigurationVersion,
} from "@/api/configurations";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { BusinessPolicyPayload } from "@/types/api";

const SAMPLE_SYNTHETIC_POLICY: BusinessPolicyPayload = {
  pricing_cost: {
    minimum_selling_price: "5.00",
    require_cost_basis_for_margin: true,
    allow_sale_below_cost: false,
    max_price_change_pct: "50.00",
  },
  margin_thresholds: {
    minimum_net_margin_pct: "12.00",
    warning_margin_pct: "18.00",
  },
  discount_limits: {
    max_item_discount_pct: "35.00",
    max_order_discount_pct: "40.00",
    max_order_discount_amount: "250.00",
  },
  promotion_compatibility: {
    allow_promotion_stacking: false,
    incompatible_promotion_pairs: [],
    stacking_priority_mode: "highest_priority_first",
  },
  coupon_rules: {
    max_coupons_per_order: 1,
    allow_coupon_with_promotion: false,
    enforce_single_use_atomicity: true,
    enforce_validity_window: true,
  },
  inventory_policy: {
    availability_formula: "on_hand_minus_reserved_allocated_safety",
    allow_negative_available_to_sell: false,
    reservation_ttl_seconds: 900,
    concurrency_control_mode: "atomic_row_lock",
    default_safety_stock: 0,
  },
  order_checkout: {
    max_quantity_per_sku: 20,
    max_order_total: "5000.00",
    require_reservation_before_commit: true,
    allow_partial_fulfillment: false,
  },
  return_refund: {
    return_window_days: 30,
    allow_partial_returns: true,
    max_refund_exceeds_paid_amount: false,
    idempotent_refund_enforcement: true,
    restock_on_return: true,
  },
  loyalty_rules: {
    loyalty_enabled: true,
    earn_points_per_currency_unit: "1.00",
    point_redemption_value: "0.01",
    allow_loyalty_with_coupons: true,
    reverse_points_on_return: "proportional",
  },
  overrides: {
    channel_overrides: [],
    location_overrides: [],
  },
};

export function BusinessConfigurationPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWriteConfig = hasPermission("configurations:write");
  const canPublishConfig = hasPermission("configurations:publish");
  const canWriteCampaigns = hasPermission("campaigns:write");
  const canPublishCampaigns = hasPermission("campaigns:publish");

  const [selectedConfigId, setSelectedConfigId] = useState("");
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [newConfigName, setNewConfigName] = useState("");
  const [newConfigDesc, setNewConfigDesc] = useState("");
  const [changeReason, setChangeReason] = useState("");
  const [policyDraft, setPolicyDraft] = useState<BusinessPolicyPayload>(SAMPLE_SYNTHETIC_POLICY);

  // Comparison state
  const [compareFrom, setCompareFrom] = useState<number>(1);
  const [compareTo, setCompareTo] = useState<number>(1);
  const [compareEnabled, setCompareEnabled] = useState(false);

  // Campaign creation state
  const [campaignName, setCampaignName] = useState("");
  const [campaignChannels, setCampaignChannels] = useState("WEB");
  const [campaignLocations, setCampaignLocations] = useState("NYC-01");
  const [campaignPromos, setCampaignPromos] = useState("");
  const [campaignCoupons, setCampaignCoupons] = useState("");
  const [campaignReason, setCampaignReason] = useState("");

  const configsQuery = useQuery({
    queryKey: ["configurations", "list", activeTenant?.id],
    queryFn: fetchConfigurations,
  });

  const detailQuery = useQuery({
    queryKey: ["configurations", "detail", selectedConfigId],
    queryFn: () => fetchConfigurationDetail(selectedConfigId),
    enabled: Boolean(selectedConfigId),
  });

  const compareQuery = useQuery({
    queryKey: ["configurations", "compare", selectedConfigId, compareFrom, compareTo],
    queryFn: () => compareConfigurationVersions(selectedConfigId, compareFrom, compareTo),
    enabled: Boolean(selectedConfigId && compareEnabled && compareFrom >= 1 && compareTo >= 1),
  });

  const campaignsQuery = useQuery({
    queryKey: ["campaigns", "list", activeTenant?.id],
    queryFn: fetchCampaigns,
  });

  useEffect(() => {
    const items = configsQuery.data ?? [];
    if (!selectedConfigId && items.length > 0) {
      setSelectedConfigId(items[0].id);
    }
  }, [configsQuery.data, selectedConfigId]);

  const versions = detailQuery.data?.versions ?? [];
  const selectedVersion =
    versions.find((v) => v.id === selectedVersionId) ?? versions[0] ?? null;

  useEffect(() => {
    if (selectedVersion) {
      setPolicyDraft(selectedVersion.policy_payload);
      setChangeReason(selectedVersion.change_reason);
      if (versions.length >= 2) {
        setCompareFrom(versions[versions.length - 1].version_number);
        setCompareTo(versions[0].version_number);
      }
    }
  }, [selectedVersion?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const createConfigMutation = useMutation({
    mutationFn: createConfiguration,
    onSuccess: (created) => {
      setNewConfigName("");
      setNewConfigDesc("");
      setSelectedConfigId(created.id);
      if (created.versions[0]) {
        setSelectedVersionId(created.versions[0].id);
      }
      void queryClient.invalidateQueries({ queryKey: ["configurations", "list"] });
    },
  });

  const updateDraftMutation = useMutation({
    mutationFn: ({
      configId,
      versionId,
      reason,
      policy,
    }: {
      configId: string;
      versionId: string;
      reason: string;
      policy: BusinessPolicyPayload;
    }) =>
      updateDraftConfigurationVersion(configId, versionId, {
        change_reason: reason,
        policy_payload: policy,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["configurations", "detail", selectedConfigId] });
    },
  });

  const publishVersionMutation = useMutation({
    mutationFn: ({ configId, versionId }: { configId: string; versionId: string }) =>
      publishConfigurationVersion(configId, versionId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["configurations", "detail", selectedConfigId] });
      void queryClient.invalidateQueries({ queryKey: ["configurations", "list"] });
    },
  });

  const cloneDraftMutation = useMutation({
    mutationFn: ({
      configId,
      sourceVersionId,
    }: {
      configId: string;
      sourceVersionId: string;
    }) =>
      createConfigurationVersion(configId, {
        change_reason: "New draft cloned for policy update",
        source_version_id: sourceVersionId,
      }),
    onSuccess: (createdVer) => {
      setSelectedVersionId(createdVer.id);
      void queryClient.invalidateQueries({ queryKey: ["configurations", "detail", selectedConfigId] });
    },
  });

  const createCampaignMutation = useMutation({
    mutationFn: createCampaign,
    onSuccess: async (created) => {
      setCampaignName("");
      setCampaignReason("");
      if (canPublishCampaigns && created.versions[0]) {
        await publishCampaignVersion(created.id, created.versions[0].id);
      }
      void queryClient.invalidateQueries({ queryKey: ["campaigns", "list"] });
    },
  });

  if (configsQuery.isLoading) {
    return <LoadingState label="Loading business configurations" />;
  }

  if (configsQuery.error) {
    return (
      <ErrorState
        title="Unable to load configurations"
        message={
          configsQuery.error instanceof Error
            ? configsQuery.error.message
            : "Failed to load business configurations."
        }
        correlationId={
          configsQuery.error instanceof ApiError ? configsQuery.error.correlationId : null
        }
        onRetry={() => void configsQuery.refetch()}
      />
    );
  }

  const configs = configsQuery.data ?? [];
  const isDraftEditable = Boolean(selectedVersion && selectedVersion.status === "draft" && canWriteConfig);
  const publishedConfigVersions = versions.filter(
    (v) => v.status === "published" || v.status === "superseded"
  );

  const handleCreateConfig = (e: FormEvent) => {
    e.preventDefault();
    createConfigMutation.mutate({
      name: newConfigName,
      description: newConfigDesc,
      change_reason: changeReason || "Initial policy draft",
      policy_payload: policyDraft,
    });
  };

  const handleSaveDraft = (e: FormEvent) => {
    e.preventDefault();
    if (!selectedConfigId || !selectedVersion) return;
    updateDraftMutation.mutate({
      configId: selectedConfigId,
      versionId: selectedVersion.id,
      reason: changeReason,
      policy: policyDraft,
    });
  };

  const handleCreateCampaign = (e: FormEvent) => {
    e.preventDefault();
    const targetConfigVersion =
      publishedConfigVersions.find((v) => v.status === "published") ?? publishedConfigVersions[0];
    if (!targetConfigVersion) return;

    const splitCsv = (raw: string) =>
      raw
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

    createCampaignMutation.mutate({
      name: campaignName,
      description: "Pre-launch campaign bound to immutable configuration version",
      business_configuration_version_id: targetConfigVersion.id,
      target_channel_codes: splitCsv(campaignChannels),
      target_location_codes: splitCsv(campaignLocations),
      promotion_codes: splitCsv(campaignPromos),
      coupon_codes: splitCsv(campaignCoupons),
      change_reason: campaignReason || "Initial campaign setup",
    });
  };

  const actionError =
    createConfigMutation.error ??
    updateDraftMutation.error ??
    publishVersionMutation.error ??
    cloneDraftMutation.error ??
    createCampaignMutation.error;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Business Configuration & Campaigns</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Author explicit pricing, margin, promotion, coupon, inventory, return, and loyalty
          policies with immutable version history.
        </p>
      </div>

      {actionError ? (
        <ErrorState
          title="Configuration action failed"
          message={actionError instanceof Error ? actionError.message : "Validation error."}
          correlationId={actionError instanceof ApiError ? actionError.correlationId : null}
        />
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-1">
          <CardHeader>
            <CardTitle>Configurations</CardTitle>
            <CardDescription>Select a configuration or create a new baseline.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {configs.length === 0 ? (
              <EmptyState
                title="No configurations yet"
                description="Create a configuration below using explicit retailer rules."
              />
            ) : (
              <div className="divide-y rounded-md border">
                {configs.map((cfg) => (
                  <button
                    key={cfg.id}
                    type="button"
                    onClick={() => {
                      setSelectedConfigId(cfg.id);
                      setSelectedVersionId("");
                      setCompareEnabled(false);
                    }}
                    className={`flex w-full items-center justify-between p-3 text-left text-sm ${
                      cfg.id === selectedConfigId ? "bg-primary/5 font-medium" : ""
                    }`}
                  >
                    <span>{cfg.name}</span>
                    <Badge variant={cfg.active_published_version_id ? "success" : "secondary"}>
                      {cfg.active_published_version_id ? "Published" : "Draft Only"}
                    </Badge>
                  </button>
                ))}
              </div>
            )}

            {canWriteConfig ? (
              <form onSubmit={handleCreateConfig} className="space-y-3 border-t pt-4">
                <div className="flex items-center justify-between">
                  <p className="text-sm font-medium">New Configuration</p>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setPolicyDraft(SAMPLE_SYNTHETIC_POLICY)}
                  >
                    Load Sample Preset
                  </Button>
                </div>
                <Input
                  required
                  placeholder="Configuration Name"
                  value={newConfigName}
                  onChange={(e) => setNewConfigName(e.target.value)}
                />
                <Input
                  placeholder="Description (optional)"
                  value={newConfigDesc}
                  onChange={(e) => setNewConfigDesc(e.target.value)}
                />
                <Input
                  required
                  minLength={3}
                  placeholder="Change reason (e.g. Initial Q4 baseline)"
                  value={changeReason}
                  onChange={(e) => setChangeReason(e.target.value)}
                />
                <Button type="submit" size="sm" disabled={createConfigMutation.isPending}>
                  {createConfigMutation.isPending ? "Creating..." : "Create Draft Configuration"}
                </Button>
              </form>
            ) : null}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>
                  {detailQuery.data?.name ?? "Policy Editor"}{" "}
                  {selectedVersion ? `— v${selectedVersion.version_number}` : ""}
                </CardTitle>
                <CardDescription>
                  Published versions are immutable. Clone a new draft to modify policies.
                </CardDescription>
              </div>
              {selectedVersion ? (
                <Badge
                  variant={
                    selectedVersion.status === "published"
                      ? "success"
                      : selectedVersion.status === "draft"
                        ? "warning"
                        : "secondary"
                  }
                >
                  {selectedVersion.status.toUpperCase()}
                </Badge>
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="space-y-6">
            {versions.length > 0 ? (
              <div className="flex flex-wrap items-center gap-2">
                {versions.map((ver) => (
                  <Button
                    key={ver.id}
                    type="button"
                    size="sm"
                    variant={selectedVersion?.id === ver.id ? "default" : "outline"}
                    onClick={() => setSelectedVersionId(ver.id)}
                  >
                    v{ver.version_number} ({ver.status})
                  </Button>
                ))}
                {selectedVersion && selectedVersion.status !== "draft" && canWriteConfig ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      cloneDraftMutation.mutate({
                        configId: selectedConfigId,
                        sourceVersionId: selectedVersion.id,
                      })
                    }
                  >
                    Clone to New Draft
                  </Button>
                ) : null}
              </div>
            ) : null}

            {selectedVersion && selectedVersion.status !== "draft" ? (
              <Alert>
                <AlertTitle>Immutable Version (Hash: {selectedVersion.content_hash.slice(0, 16)}...)</AlertTitle>
                <AlertDescription>
                  Reason: {selectedVersion.change_reason}. Published versions cannot be altered.
                </AlertDescription>
              </Alert>
            ) : null}

            <form onSubmit={handleSaveDraft} className="space-y-4 text-sm">
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Min Net Margin (%)</Label>
                  <Input
                    disabled={!isDraftEditable}
                    value={policyDraft.margin_thresholds.minimum_net_margin_pct}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        margin_thresholds: {
                          ...prev.margin_thresholds,
                          minimum_net_margin_pct: e.target.value,
                        },
                      }))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Min Selling Price Floor</Label>
                  <Input
                    disabled={!isDraftEditable}
                    value={policyDraft.pricing_cost.minimum_selling_price ?? ""}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        pricing_cost: {
                          ...prev.pricing_cost,
                          minimum_selling_price: e.target.value || null,
                        },
                      }))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Max Order Discount (%)</Label>
                  <Input
                    disabled={!isDraftEditable}
                    value={policyDraft.discount_limits.max_order_discount_pct}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        discount_limits: {
                          ...prev.discount_limits,
                          max_order_discount_pct: e.target.value,
                        },
                      }))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Max Coupons Per Order</Label>
                  <Input
                    type="number"
                    disabled={!isDraftEditable}
                    value={policyDraft.coupon_rules.max_coupons_per_order}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        coupon_rules: {
                          ...prev.coupon_rules,
                          max_coupons_per_order: Number(e.target.value) || 0,
                        },
                      }))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Inventory Concurrency Mode</Label>
                  <Select
                    disabled={!isDraftEditable}
                    value={policyDraft.inventory_policy.concurrency_control_mode}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        inventory_policy: {
                          ...prev.inventory_policy,
                          concurrency_control_mode: e.target.value as BusinessPolicyPayload["inventory_policy"]["concurrency_control_mode"],
                        },
                      }))
                    }
                  >
                    <option value="atomic_row_lock">atomic_row_lock</option>
                    <option value="optimistic_version_check">optimistic_version_check</option>
                    <option value="unprotected_demo">unprotected_demo</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Return Window (Days)</Label>
                  <Input
                    type="number"
                    disabled={!isDraftEditable}
                    value={policyDraft.return_refund.return_window_days}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        return_refund: {
                          ...prev.return_refund,
                          return_window_days: Number(e.target.value) || 0,
                        },
                      }))
                    }
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Loyalty Return Reversal Policy</Label>
                  <Select
                    disabled={!isDraftEditable}
                    value={policyDraft.loyalty_rules.reverse_points_on_return}
                    onChange={(e) =>
                      setPolicyDraft((prev) => ({
                        ...prev,
                        loyalty_rules: {
                          ...prev.loyalty_rules,
                          reverse_points_on_return: e.target.value as BusinessPolicyPayload["loyalty_rules"]["reverse_points_on_return"],
                        },
                      }))
                    }
                  >
                    <option value="proportional">proportional</option>
                    <option value="full_on_any_return">full_on_any_return</option>
                    <option value="none">none</option>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label>Change Reason</Label>
                  <Input
                    required
                    disabled={!isDraftEditable}
                    value={changeReason}
                    onChange={(e) => setChangeReason(e.target.value)}
                  />
                </div>
              </div>

              {selectedVersion && isDraftEditable ? (
                <div className="flex flex-wrap gap-2">
                  <Button type="submit" variant="outline" disabled={updateDraftMutation.isPending}>
                    {updateDraftMutation.isPending ? "Saving Draft..." : "Save Draft Changes"}
                  </Button>
                  {canPublishConfig ? (
                    <Button
                      type="button"
                      disabled={publishVersionMutation.isPending}
                      onClick={() =>
                        publishVersionMutation.mutate({
                          configId: selectedConfigId,
                          versionId: selectedVersion.id,
                        })
                      }
                    >
                      {publishVersionMutation.isPending
                        ? "Publishing..."
                        : `Publish v${selectedVersion.version_number}`}
                    </Button>
                  ) : null}
                </div>
              ) : null}
            </form>

            {versions.length >= 2 ? (
              <div className="space-y-3 border-t pt-4">
                <p className="text-sm font-semibold">Compare Versions</p>
                <div className="flex flex-wrap items-center gap-2">
                  <Select
                    className="w-28"
                    value={compareFrom}
                    onChange={(e) => setCompareFrom(Number(e.target.value))}
                  >
                    {versions.map((v) => (
                      <option key={v.id} value={v.version_number}>
                        v{v.version_number}
                      </option>
                    ))}
                  </Select>
                  <span className="text-xs text-muted-foreground">vs</span>
                  <Select
                    className="w-28"
                    value={compareTo}
                    onChange={(e) => setCompareTo(Number(e.target.value))}
                  >
                    {versions.map((v) => (
                      <option key={v.id} value={v.version_number}>
                        v{v.version_number}
                      </option>
                    ))}
                  </Select>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => setCompareEnabled(true)}
                  >
                    Compare
                  </Button>
                </div>

                {compareQuery.data ? (
                  <div className="rounded-md border p-3 text-xs">
                    <p className="font-semibold">
                      {compareQuery.data.difference_count} difference(s) between v
                      {compareQuery.data.from_version} and v{compareQuery.data.to_version}
                    </p>
                    <div className="mt-2 space-y-1">
                      {compareQuery.data.differences.map((diff) => (
                        <div key={diff.path} className="font-mono">
                          [{diff.change_type}] {diff.path}: {JSON.stringify(diff.old_value)} →{" "}
                          {JSON.stringify(diff.new_value)}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Launch Campaigns</CardTitle>
          <CardDescription>
            Every campaign version pins explicitly to an immutable published configuration version.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {canWriteCampaigns ? (
            <form onSubmit={handleCreateCampaign} className="grid gap-3 md:grid-cols-3">
              <Input
                required
                placeholder="Campaign Name"
                value={campaignName}
                onChange={(e) => setCampaignName(e.target.value)}
              />
              <Input
                placeholder="Channel codes (e.g. WEB,POS)"
                value={campaignChannels}
                onChange={(e) => setCampaignChannels(e.target.value)}
              />
              <Input
                placeholder="Location codes (e.g. NYC-01)"
                value={campaignLocations}
                onChange={(e) => setCampaignLocations(e.target.value)}
              />
              <Input
                placeholder="Promotion codes (optional)"
                value={campaignPromos}
                onChange={(e) => setCampaignPromos(e.target.value)}
              />
              <Input
                placeholder="Coupon codes (optional)"
                value={campaignCoupons}
                onChange={(e) => setCampaignCoupons(e.target.value)}
              />
              <Input
                required
                minLength={3}
                placeholder="Campaign reason"
                value={campaignReason}
                onChange={(e) => setCampaignReason(e.target.value)}
              />
              <div className="md:col-span-3">
                <Button
                  type="submit"
                  size="sm"
                  disabled={publishedConfigVersions.length === 0 || createCampaignMutation.isPending}
                >
                  {publishedConfigVersions.length === 0
                    ? "Publish a Configuration Version First"
                    : createCampaignMutation.isPending
                      ? "Creating Campaign..."
                      : "Create & Publish Campaign"}
                </Button>
              </div>
            </form>
          ) : null}

          {(campaignsQuery.data ?? []).length === 0 ? (
            <EmptyState
              title="No campaigns created"
              description="Publish a business configuration version, then bind a campaign to it."
            />
          ) : (
            <div className="divide-y rounded-md border">
              {(campaignsQuery.data ?? []).map((camp) => (
                <div key={camp.id} className="flex items-center justify-between p-3 text-sm">
                  <div>
                    <p className="font-medium">{camp.name}</p>
                    <p className="text-xs text-muted-foreground">{camp.description}</p>
                  </div>
                  <Badge variant={camp.active_published_version_id ? "success" : "secondary"}>
                    {camp.active_published_version_id ? "Published" : "Draft"}
                  </Badge>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
