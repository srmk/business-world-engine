import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Building2, Globe, Store } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRetailerQuery } from "@/hooks/useCatalog";
import { getOnboardingState, type IntegrationState } from "@/services/onboardingService";
import { ApiError } from "@/services/apiClient";

const STATE_LABELS: Record<IntegrationState, string> = {
  connected: "Connected",
  demo_connected: "Demo connected",
  not_connected: "Not connected",
  requires_configuration: "Configuration required",
};

function stateVariant(state: IntegrationState) {
  if (state === "connected" || state === "demo_connected") return "success";
  if (state === "requires_configuration") return "warning";
  return "outline";
}

export function BusinessEnvironmentPage() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const onboardingQuery = useQuery({
    queryKey: ["onboarding", "profile-summary"],
    queryFn: getOnboardingState,
    enabled: Boolean(user),
  });
  const retailerQuery = useRetailerQuery(isDemo);
  const configuration = onboardingQuery.data?.configuration;
  const retailerName = isDemo
    ? retailerQuery.data?.name ?? "UrbanStyle"
    : configuration?.business_name ?? user?.company_name ?? "Your business";
  const country =
    configuration?.country ??
    (isDemo ? retailerQuery.data?.stores.find((store) => store.country)?.country : null);
  const businessDetails = [
    configuration?.industry ?? retailerQuery.data?.industry,
    country,
    configuration?.currency ?? retailerQuery.data?.currency,
  ].filter(Boolean);

  if (onboardingQuery.isLoading || (isDemo && retailerQuery.isLoading)) {
    return <LoadingState label="Loading business environment" />;
  }
  const error = onboardingQuery.error ?? (isDemo ? retailerQuery.error : null);
  if (error) {
    return (
      <ErrorState
        title="Unable to load business environment"
        message={error instanceof Error ? error.message : "Business configuration could not be loaded."}
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={() => {
          void onboardingQuery.refetch();
          if (isDemo) void retailerQuery.refetch();
        }}
      />
    );
  }

  const channels = isDemo
    ? retailerQuery.data?.stores.map((store) => ({
        key: store.id,
        label:
          store.channel_type === "ecommerce"
            ? "Ecommerce Website"
            : "Physical Store / POS",
        detail: store.name,
      })) ?? []
    : (configuration?.selected_channels ?? []).map((channel) => ({
        key: channel,
        label:
          channel === "ecommerce"
            ? "Ecommerce Website"
            : channel === "physical_retail"
              ? "Physical Store"
              : channel.replaceAll("_", " "),
        detail: "Configured during retailer onboarding",
      }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Business Environment</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Retail profile, configured sales channels, and integration connection states.
          </p>
        </div>
        <Badge variant={isDemo ? "success" : "outline"}>
          {isDemo ? "UrbanStyle demo environment" : "Saved configuration"}
        </Badge>
      </div>

      <Alert>
        <AlertTitle>Saved manual setup</AlertTitle>
        <AlertDescription>
          This page summarizes the business profile and channels entered during onboarding.
          Channel selections are not live retailer-system connections. Add products and stock
          manually from{" "}
          <Link className="font-medium underline underline-offset-4" to="/products">
            Products &amp; Inventory
          </Link>
          . Stock entry currently uses one shared pool for online and physical channels.
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-primary" />
            {retailerName}
          </CardTitle>
          <CardDescription>
            {businessDetails.length ? businessDetails.join(" · ") : "Business details not specified"}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-3">
          <div className="rounded-md border p-3">
            <p className="text-muted-foreground">Physical stores</p>
            <p className="mt-1 font-semibold">
              {isDemo
                ? retailerQuery.data?.physical_store_count ?? "Unavailable"
                : configuration?.physical_store_count ?? "Not configured"}
            </p>
          </div>
          <div className="rounded-md border p-3">
            <p className="text-muted-foreground">Inventory model</p>
            <p className="mt-1 font-semibold">
              {isDemo && retailerQuery.data
                ? retailerQuery.data.shared_inventory_enabled
                  ? "Shared inventory"
                  : "Separate inventory"
                : configuration?.inventory_model?.replaceAll("_", " ") ?? "Not configured"}
            </p>
          </div>
          {configuration?.ecommerce_website_url ? (
            <div className="rounded-md border p-3">
              <p className="text-muted-foreground">Ecommerce website</p>
              <p className="mt-1 break-all font-medium">
                {configuration.ecommerce_website_url}
              </p>
            </div>
          ) : !isDemo ? (
            <div className="rounded-md border p-3">
              <p className="text-muted-foreground">Ecommerce website</p>
              <p className="mt-1 font-medium">Not configured</p>
            </div>
          ) : null}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Sales channels</CardTitle>
            <CardDescription>
              {isDemo
                ? "Demo channels available in the simulated environment."
                : "Channels selected during onboarding; these are not external connections."}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {channels.length ? (
              channels.map((channel) => (
                <div key={channel.key} className="flex items-center justify-between gap-3 rounded-md border p-3">
                  <div className="flex items-center gap-2">
                    {channel.label === "Ecommerce Website" ? (
                      <Globe className="h-4 w-4 text-primary" aria-hidden="true" />
                    ) : (
                      <Store className="h-4 w-4 text-primary" aria-hidden="true" />
                    )}
                    <div>
                      <p className="text-sm font-medium capitalize">{channel.label}</p>
                      <p className="text-xs text-muted-foreground">{channel.detail}</p>
                    </div>
                  </div>
                  <Badge variant={isDemo ? "success" : "outline"}>
                    {isDemo ? "Demo connected" : "Selected"}
                  </Badge>
                </div>
              ))
            ) : (
              <EmptyState
                title="No channels configured"
                description="Choose one or more channels in retailer onboarding."
                action={
                  <Link
                    className={buttonVariants({ size: "sm", variant: "outline" })}
                    to="/onboarding"
                  >
                      Configure channels <ArrowRight className="h-4 w-4" />
                  </Link>
                }
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Business systems</CardTitle>
            <CardDescription>
              {isDemo
                ? "Demo system states are simulated; no external platform is connected."
                : "No external platform is connected. These are setup states, not live connection checks."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {onboardingQuery.data?.integration_systems.length ? (
              <ul className="space-y-3">
                {onboardingQuery.data.integration_systems.map((system) => (
                  <li
                    key={system.key}
                    className="flex items-center justify-between gap-3 border-b pb-3 last:border-0 last:pb-0"
                    title={system.detail}
                  >
                    <span className="text-sm">{system.label}</span>
                    <Badge variant={stateVariant(system.state)}>
                      {STATE_LABELS[system.state]}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">No integration status is available.</p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
