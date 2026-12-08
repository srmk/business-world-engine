import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  ClipboardCheck,
  LoaderCircle,
  Save,
  ShieldCheck,
} from "lucide-react";
import { useMemo } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  fetchActiveRetailer,
  fetchCampaigns,
  fetchManagedProducts,
  fetchPersonas,
  fetchShopperPopulationConfiguration,
  fetchShoppers,
  saveShopperPopulationConfiguration,
} from "@/services/catalogService";
import {
  launchReviewedSimulation,
  validateSimulationReview,
} from "@/services/simulationService";
import type {
  CampaignChannel,
  ShopperPersonaType,
  SimulationReviewValidation,
} from "@/types/api";

const PERSONA_ORDER: ShopperPersonaType[] = [
  "coupon_stacker",
  "cross_channel_returner",
  "flash_buyer",
  "normal_shopper",
];

const PERSONA_LABELS: Record<ShopperPersonaType, string> = {
  coupon_stacker: "Coupon Stackers",
  cross_channel_returner: "Cross-Channel Returners",
  flash_buyer: "Flash Buyers",
  normal_shopper: "Normal Shoppers",
};

const CHANNEL_LABELS: Record<CampaignChannel, string> = {
  ecommerce: "Ecommerce website",
  physical_store: "Physical store",
  pos: "POS system",
  marketplace: "Marketplace",
  mobile_app: "Mobile application",
};

const SAFETY_CHECKS = [
  {
    name: "Margin Floor Protection",
    description:
      "Verify the final selling price does not fall below product cost or the configured minimum margin.",
  },
  {
    name: "Shared Inventory Integrity",
    description:
      "Verify stock cannot be sold more than once across ecommerce and physical stores.",
  },
  {
    name: "Price Anomaly Detection",
    description:
      "Verify product prices remain within permitted business pricing limits.",
  },
  {
    name: "Loyalty Refund Reconciliation",
    description:
      "Verify earned or redeemed loyalty points are correctly reversed when applicable refunds are processed.",
  },
];

function formatCurrency(value: string | number, currency: string): string {
  const numericValue = Number(value);
  if (!Number.isFinite(numericValue)) return `${value} ${currency}`;
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(numericValue);
}

function formatDate(value: string | null): string {
  if (!value) return "Not scheduled";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function discountLabel(
  discountType: "percentage" | "fixed_amount",
  discountValue: number,
  currency: string
): string {
  return discountType === "percentage"
    ? `${discountValue}%`
    : formatCurrency(discountValue, currency);
}

function validationErrorText(query: { error: unknown; data?: SimulationReviewValidation }) {
  if (query.error instanceof Error) return query.error.message;
  return query.data?.errors.join(" ") || "Saved configuration validation failed.";
}

export function SimulationReviewWorkspace() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const campaignIdFromUrl = searchParams.get("campaignId");

  const retailerQuery = useQuery({
    queryKey: ["active-retailer"],
    queryFn: fetchActiveRetailer,
    enabled: isDemo,
  });
  const productsQuery = useQuery({
    queryKey: ["simulation-review-products"],
    queryFn: () =>
      fetchManagedProducts({
        search: "",
        category: "",
        stockStatus: "all",
        productStatus: "active",
        sortBy: "name",
        sortOrder: "asc",
        page: 1,
        pageSize: 100,
      }),
    enabled: isDemo,
  });
  const campaignsQuery = useQuery({
    queryKey: ["campaigns"],
    queryFn: fetchCampaigns,
    enabled: isDemo,
  });
  const populationQuery = useQuery({
    queryKey: ["shopper-population"],
    queryFn: fetchShopperPopulationConfiguration,
    enabled: isDemo,
  });
  const personasQuery = useQuery({
    queryKey: ["personas"],
    queryFn: fetchPersonas,
    enabled: isDemo,
  });
  const shoppersQuery = useQuery({
    queryKey: ["shoppers"],
    queryFn: fetchShoppers,
    enabled: isDemo,
  });

  const campaigns = campaignsQuery.data ?? [];
  const selectedCampaign = campaignIdFromUrl
    ? campaigns.find((campaign) => campaign.id === campaignIdFromUrl)
    : campaigns.find((campaign) => campaign.code === "WEEKEND-SALE") ?? campaigns[0];
  const campaignConfig = selectedCampaign?.structured_config;
  const retailer = retailerQuery.data;
  const population = populationQuery.data;
  const activeShoppers = useMemo(
    () =>
      (shoppersQuery.data ?? []).filter(
        (shopper) => shopper.customer_id.startsWith("CUST-") && shopper.status === "ready"
      ),
    [shoppersQuery.data]
  );
  const validationQuery = useQuery({
    queryKey: ["simulation-review-validation", retailer?.id, selectedCampaign?.id],
    queryFn: () => validateSimulationReview({ campaign_id: selectedCampaign!.id }),
    enabled: isDemo && Boolean(retailer && selectedCampaign),
    refetchOnWindowFocus: false,
  });

  const launchMutation = useMutation({
    mutationFn: () => {
      if (!selectedCampaign || !population) {
        throw new Error("Campaign and saved shopper configuration must be loaded first.");
      }
      return launchReviewedSimulation({
        name: `${selectedCampaign.name} simulation`,
        shopper_count: population.total_shoppers,
        execute_in_background: true,
        campaign_id: selectedCampaign.id,
        simulation_mode: "VULNERABLE",
        concurrency_level: population.simulation_settings.concurrency_level,
        max_tool_calls_per_shopper:
          population.simulation_settings.max_tool_calls_per_shopper,
        seed: population.simulation_settings.seed,
        reset_sandbox_state: population.simulation_settings.reset_sandbox_state,
      });
    },
    onSuccess: async (simulation) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["simulations"] }),
        queryClient.invalidateQueries({ queryKey: ["dashboard", "simulations"] }),
      ]);
      navigate(`/simulations/${simulation.id}/live`);
    },
  });

  const saveDraftMutation = useMutation({
    mutationFn: () => {
      if (!population) throw new Error("Shopper configuration has not loaded.");
      return saveShopperPopulationConfiguration(population);
    },
  });

  const pageQueries = [
    retailerQuery,
    productsQuery,
    campaignsQuery,
    populationQuery,
    personasQuery,
    shoppersQuery,
  ];
  const loadError = pageQueries.find((query) => query.error)?.error;
  const isLoading = pageQueries.some((query) => query.isLoading);
  const productCatalog = productsQuery.data;
  const readyToLaunch = validationQuery.data?.configuration_valid === true;
  const canLaunch =
    readyToLaunch && !validationQuery.isFetching && !launchMutation.isPending && Boolean(population);

  if (!isDemo) {
    return (
      <Alert variant="warning">
        <AlertTitle>Simulation review is not available for this retailer yet</AlertTitle>
        <AlertDescription>
          The current simulation API is backed by the UrbanStyle demo business and is not
          tenant-scoped. No simulation will be launched for this account.
        </AlertDescription>
      </Alert>
    );
  }

  if (isLoading) return <LoadingState label="Loading saved simulation configuration" />;
  if (loadError instanceof Error) {
    return (
      <ErrorState
        title="Unable to load simulation configuration"
        message={loadError.message}
        onRetry={() => pageQueries.forEach((query) => void query.refetch())}
      />
    );
  }

  if (!retailer || !productCatalog || !population) {
    return (
      <EmptyState
        title="Simulation configuration is incomplete"
        description="Complete retailer setup, products, campaign, and AI shopper configuration before review."
      />
    );
  }

  const campaignSelectionMissing = Boolean(campaignIdFromUrl && !selectedCampaign);
  const activeStores = retailer.stores.filter((store) => store.is_active);
  const loadedProducts = productCatalog.items;
  const pricedProductCount = loadedProducts.filter(
    (product) =>
      Number.isFinite(Number(product.cost_price)) &&
      Number.isFinite(Number(product.selling_price))
  ).length;
  const personaSettings = new Map(
    population.personas.map((persona) => [persona.persona_type, persona])
  );
  const intensityCounts = population.personas.reduce(
    (counts, persona) => {
      counts[persona.behavior_intensity] += 1;
      return counts;
    },
    { low: 0, medium: 0, high: 0 }
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium text-primary">UrbanStyle · Demo Environment</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight">Review Your Simulation</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Verify the saved business, products, campaign, and AI shopper configuration before
            launching.
          </p>
        </div>
        <Badge variant="outline">Review step</Badge>
      </div>

      <Card>
        <CardContent className="grid gap-3 pt-5 sm:grid-cols-5">
          {["Business Setup", "Products", "Campaign", "AI Shoppers", "Review"].map(
            (step, index) => (
              <div
                key={step}
                className={`flex items-center gap-2 text-sm ${
                  index === 4 ? "font-semibold text-primary" : "text-muted-foreground"
                }`}
              >
                <span
                  className={`flex h-7 w-7 items-center justify-center rounded-full border text-xs ${
                    index === 4 ? "border-primary bg-primary text-primary-foreground" : ""
                  }`}
                >
                  {index + 1}
                </span>
                {step}
              </div>
            )
          )}
        </CardContent>
      </Card>

      {validationQuery.isLoading ? (
        <Alert>
          <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" />
          <AlertTitle className="inline">Validating saved configuration…</AlertTitle>
          <AlertDescription>
            The backend is checking the selected campaign, shared inventory, and saved shopper
            cohort. Safety checks remain pending until simulation execution.
          </AlertDescription>
        </Alert>
      ) : validationQuery.error ? (
        <Alert variant="destructive">
          <AlertTitle>Configuration validation could not be completed</AlertTitle>
          <AlertDescription>
            {validationErrorText(validationQuery)}
            <Button
              className="ml-3"
              size="sm"
              variant="outline"
              onClick={() => void validationQuery.refetch()}
            >
              Retry validation
            </Button>
          </AlertDescription>
        </Alert>
      ) : validationQuery.data?.configuration_valid ? (
        <Alert>
          <CheckCircle2 className="mr-2 inline h-4 w-4" />
          <AlertTitle className="inline">Your simulation is ready to run.</AlertTitle>
          <AlertDescription>
            The backend confirmed that the selected saved inputs are available. This is not a
            safety verdict; all four business checks are pending until the run completes.
          </AlertDescription>
        </Alert>
      ) : validationQuery.data ? (
        <Alert variant="warning">
          <CircleAlert className="mr-2 inline h-4 w-4" />
          <AlertTitle className="inline">Resolve configuration validation items</AlertTitle>
          <AlertDescription>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {validationQuery.data.errors.map((error) => (
                <li key={error}>{error}</li>
              ))}
            </ul>
          </AlertDescription>
        </Alert>
      ) : null}

      {launchMutation.error ? (
        <Alert variant="destructive">
          <AlertTitle>Simulation was not launched</AlertTitle>
          <AlertDescription>{launchMutation.error.message}</AlertDescription>
        </Alert>
      ) : null}
      {saveDraftMutation.isSuccess ? (
        <Alert>
          <AlertTitle>Configuration draft saved</AlertTitle>
          <AlertDescription>
            The shopper configuration was saved. The selected campaign and product catalog are
            already persisted, and no simulation was started.
          </AlertDescription>
        </Alert>
      ) : null}
      {saveDraftMutation.error ? (
        <Alert variant="destructive">
          <AlertTitle>Unable to save configuration draft</AlertTitle>
          <AlertDescription>{saveDraftMutation.error.message}</AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle>Business environment</CardTitle>
              <CardDescription>Saved retailer and channel setup</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => navigate("/environment")}>
              Edit
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <SummaryLine label="Retailer" value={retailer.name} />
            <SummaryLine label="Industry" value={retailer.industry} />
            <SummaryLine label="Currency" value={retailer.currency} />
            <SummaryLine
              label="Physical stores"
              value={String(retailer.physical_store_count)}
            />
            <SummaryLine
              label="Sales channels"
              value={
                activeStores.length
                  ? activeStores
                      .map(
                        (store) =>
                          CHANNEL_LABELS[store.channel_type as CampaignChannel] ??
                          store.channel_type
                      )
                      .join(", ")
                  : "No active channels"
              }
            />
            <SummaryLine
              label="Inventory model"
              value={retailer.shared_inventory_enabled ? "Shared inventory" : "Not shared"}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle>Products & inventory</CardTitle>
              <CardDescription>Current values from the retailer catalog</CardDescription>
            </div>
            <Button variant="outline" size="sm" onClick={() => navigate("/products")}>
              Edit Products
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <SummaryLine label="Total products" value={String(productCatalog.summary.total_products)} />
            <SummaryLine
              label="Total stock units"
              value={String(productCatalog.summary.total_stock_units)}
            />
            <SummaryLine
              label="Low stock products"
              value={String(productCatalog.summary.low_stock_products)}
            />
            <SummaryLine
              label="Out of stock"
              value={String(productCatalog.summary.out_of_stock_products)}
            />
            <SummaryLine
              label="Inventory value"
              value={formatCurrency(productCatalog.summary.inventory_value, retailer.currency)}
            />
            <SummaryLine
              label="Shared inventory"
              value={
                productCatalog.shared_inventory_enabled
                  ? "Enabled across ecommerce and store"
                  : "Not enabled"
              }
            />
            <SummaryLine
              label="Cost and selling price data"
              value={`${pricedProductCount} of ${loadedProducts.length} loaded products`}
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle>Campaign</CardTitle>
              <CardDescription>Saved campaign rules to be tested</CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                navigate(
                  `/campaigns${selectedCampaign ? `?campaignId=${encodeURIComponent(selectedCampaign.id)}` : ""}`
                )
              }
            >
              Edit Campaign
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {campaigns.length ? (
              <label className="block space-y-1 text-xs font-medium">
                Selected campaign
                <select
                  className="h-10 w-full rounded-md border border-input bg-background px-3 text-sm"
                  value={selectedCampaign?.id ?? ""}
                  onChange={(event) => setSearchParams({ campaignId: event.target.value })}
                  aria-label="Selected campaign"
                >
                  <option value="" disabled>
                    Select a saved campaign
                  </option>
                  {campaigns.map((campaign) => (
                    <option key={campaign.id} value={campaign.id}>
                      {campaign.name} · {campaign.status}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
            {campaignSelectionMissing ? (
              <Alert variant="warning">
                <AlertTitle>Selected campaign is unavailable</AlertTitle>
                <AlertDescription>
                  Choose a saved campaign or return to Campaign Builder.
                </AlertDescription>
              </Alert>
            ) : selectedCampaign && campaignConfig ? (
              <>
                <SummaryLine label="Name" value={selectedCampaign.name} />
                <SummaryLine label="Status" value={selectedCampaign.status} />
                <SummaryLine
                  label="Main discount"
                  value={discountLabel(
                    campaignConfig.discount_type,
                    campaignConfig.discount_value,
                    retailer.currency
                  )}
                />
                <SummaryLine
                  label="Loyalty coupon"
                  value={
                    campaignConfig.allow_loyalty_coupon
                      ? `${campaignConfig.coupon_code ?? "Enabled"}${
                          campaignConfig.coupon_discount_value !== null
                            ? ` · ${discountLabel(
                                campaignConfig.coupon_discount_type ?? "percentage",
                                campaignConfig.coupon_discount_value,
                                retailer.currency
                              )}`
                            : ""
                        }`
                      : "Not enabled"
                  }
                />
                <SummaryLine
                  label="Eligible channels"
                  value={
                    campaignConfig.applicable_channels.length
                      ? campaignConfig.applicable_channels
                          .map((channel) => CHANNEL_LABELS[channel])
                          .join(", ")
                      : "All configured channels"
                  }
                />
                <SummaryLine
                  label="Coupon stacking"
                  value={
                    selectedCampaign.allow_stacking || campaignConfig.allow_loyalty_coupon
                      ? "Enabled by saved rules"
                      : "Not enabled"
                  }
                />
                <SummaryLine
                  label="Campaign validity"
                  value={`${formatDate(selectedCampaign.starts_at)} — ${formatDate(
                    selectedCampaign.ends_at
                  )}`}
                />
              </>
            ) : (
              <EmptyState
                title="No saved campaign"
                description="Create and save a campaign before reviewing a simulation."
                action={<Button onClick={() => navigate("/campaigns")}>Open Campaign Builder</Button>}
              />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-start justify-between gap-3">
            <div>
              <CardTitle>AI shoppers</CardTitle>
              <CardDescription>Saved synthetic profiles and simulation settings</CardDescription>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                navigate(
                  `/shoppers${selectedCampaign ? `?campaignId=${encodeURIComponent(selectedCampaign.id)}` : ""}`
                )
              }
            >
              Edit AI Shoppers
            </Button>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <SummaryLine label="Total configured shoppers" value={String(population.total_shoppers)} />
            <SummaryLine label="Currently active profiles" value={String(activeShoppers.length)} />
            {PERSONA_ORDER.map((personaType) => (
              <SummaryLine
                key={personaType}
                label={PERSONA_LABELS[personaType]}
                value={`${personaSettings.get(personaType)?.shopper_count ?? 0} · ${
                  personaSettings.get(personaType)?.behavior_intensity ?? "medium"
                } intensity`}
              />
            ))}
            <SummaryLine
              label="Ecommerce shoppers"
              value={String(population.channel_distribution.ecommerce)}
            />
            <SummaryLine
              label="Physical-store shoppers"
              value={String(population.channel_distribution.physical_store)}
            />
            <SummaryLine
              label="Intensity settings"
              value={`${intensityCounts.high} high · ${intensityCounts.medium} medium · ${intensityCounts.low} low`}
            />
            <SummaryLine
              label="Actions per shopper"
              value={String(population.simulation_settings.max_tool_calls_per_shopper)}
            />
            <SummaryLine
              label="Concurrent shoppers"
              value={String(population.simulation_settings.concurrency_level)}
            />
            <SummaryLine
              label="Reproducibility seed"
              value={String(population.simulation_settings.seed)}
            />
            <SummaryLine
              label="Sandbox reset"
              value={population.simulation_settings.reset_sandbox_state ? "Enabled" : "Disabled"}
            />
            <SummaryLine
              label="Product dataset"
              value={`${productCatalog.summary.total_products} active retailer products`}
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Safety checks preview</CardTitle>
          <CardDescription>
            These deterministic checks will be evaluated against simulation evidence. This review
            does not assume or report any result.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-2">
          {SAFETY_CHECKS.map((check) => (
            <div key={check.name} className="rounded-lg border p-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-medium">{check.name}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">{check.description}</p>
                </div>
                <Badge variant="outline" className="whitespace-nowrap">
                  Pending Simulation Validation
                </Badge>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Launch confirmation</CardTitle>
          <CardDescription>
            {readyToLaunch
              ? "Your saved inputs passed backend configuration validation. Safety outcomes are still pending."
              : "Complete backend configuration validation before a simulation can be launched."}
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <ShieldCheck className="h-4 w-4" />
            Isolated UrbanStyle Digital Twin · {population.total_shoppers} shoppers
          </div>
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="outline" onClick={() => navigate("/simulations")}>
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
            <Button
              variant="outline"
              onClick={() => saveDraftMutation.mutate()}
              disabled={saveDraftMutation.isPending}
            >
              <Save className="h-4 w-4" />
              {saveDraftMutation.isPending ? "Saving…" : "Save as Draft"}
            </Button>
            <Button
              onClick={() => launchMutation.mutate()}
              disabled={!canLaunch || !selectedCampaign || campaignSelectionMissing}
            >
              {launchMutation.isPending ? (
                <LoaderCircle className="h-4 w-4 animate-spin" />
              ) : (
                <ClipboardCheck className="h-4 w-4" />
              )}
              {launchMutation.isPending ? "Validating and launching…" : "Launch Simulation"}
              {!launchMutation.isPending ? <ArrowRight className="h-4 w-4" /> : null}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

function SummaryLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-2 border-b pb-2 last:border-b-0 last:pb-0">
      <span className="text-muted-foreground">{label}</span>
      <span className="text-right font-medium">{value}</span>
    </div>
  );
}
