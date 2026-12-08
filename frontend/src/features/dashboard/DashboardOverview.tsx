import {
  ArrowRight,
  Bot,
  CircleAlert,
  ClipboardList,
  Globe,
  Package,
  Play,
  Settings2,
  Store,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  useCampaignsQuery,
  useProductsQuery,
  useRetailerQuery,
} from "@/hooks/useCatalog";
import { getOnboardingState, type IntegrationState } from "@/services/onboardingService";
import { fetchSimulationDashboardData } from "@/services/simulationService";
import { ApiError } from "@/services/apiClient";
import { formatUtcTimestamp } from "@/utils/format";

const INTEGRATION_LABELS: Record<IntegrationState, string> = {
  connected: "Connected",
  demo_connected: "Demo connected",
  not_connected: "Not connected",
  requires_configuration: "Configuration required",
};

function IntegrationBadge({ state }: { state: IntegrationState }) {
  const variant =
    state === "connected" || state === "demo_connected"
      ? "success"
      : state === "requires_configuration"
        ? "warning"
        : "outline";

  return <Badge variant={variant}>{INTEGRATION_LABELS[state]}</Badge>;
}

function MetricCard({
  label,
  value,
  detail,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  detail: string;
  icon: typeof Package;
}) {
  return (
    <Card>
      <CardContent className="flex items-start justify-between gap-3 p-4">
        <div className="min-w-0">
          <p className="text-sm text-muted-foreground">{label}</p>
          <p className="mt-2 text-2xl font-semibold tracking-tight">{value}</p>
          <p className="mt-1 text-xs text-muted-foreground">{detail}</p>
        </div>
        <div className="rounded-md bg-primary/10 p-2 text-primary">
          <Icon className="h-4 w-4" aria-hidden="true" />
        </div>
      </CardContent>
    </Card>
  );
}

function inventoryLabel(model: string | null | undefined, shared: boolean | undefined) {
  if (shared !== undefined) return shared ? "Shared" : "Separate";
  if (!model) return "Not configured";
  return model.replaceAll("_", " ");
}

function simulationVerdict(verdict: string | null, status: string) {
  return verdict ?? status.replaceAll("_", " ");
}

export function DashboardOverview() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const retailerQuery = useRetailerQuery(isDemo);
  const productsQuery = useProductsQuery(isDemo);
  const campaignsQuery = useCampaignsQuery(isDemo);
  const onboardingQuery = useQuery({
    queryKey: ["onboarding", "profile-summary"],
    queryFn: getOnboardingState,
    enabled: Boolean(user),
  });
  const simulationsQuery = useQuery({
    queryKey: ["dashboard", "simulations"],
    queryFn: fetchSimulationDashboardData,
    enabled: isDemo,
  });

  const profile = onboardingQuery.data?.configuration;
  const retailer = retailerQuery.data;
  const products = productsQuery.data;
  const businessName = isDemo
    ? retailer?.name ?? "UrbanStyle"
    : profile?.business_name ?? user?.company_name ?? "Your business";
  const channelCount = isDemo
    ? (retailer?.ecommerce_count ?? 0) + (retailer?.physical_store_count ?? 0)
    : (profile?.selected_channels.length ?? 0);
  const storeCount = isDemo
    ? retailer?.physical_store_count
    : profile?.physical_store_count;
  const inventory = inventoryLabel(
    profile?.inventory_model,
    retailer?.shared_inventory_enabled
  );
  const retailerError = retailerQuery.error ?? (isDemo ? productsQuery.error : null);
  const onboardingError = onboardingQuery.error;
  const simulationError = simulationsQuery.error;
  const retryBusinessData = () => {
    if (isDemo) {
      void retailerQuery.refetch();
      void productsQuery.refetch();
      void campaignsQuery.refetch();
    }
    void onboardingQuery.refetch();
    if (isDemo) void simulationsQuery.refetch();
  };

  const demoSimulations = simulationsQuery.data?.simulations ?? [];
  const integrationSystems = onboardingQuery.data?.integration_systems ?? [];
  const demoChannels = retailer?.stores ?? [];
  const onboardingChannels = profile?.selected_channels ?? [];

  return (
    <div className="space-y-6">
      <section className="rounded-xl border bg-card p-5 shadow-sm sm:p-7">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-2xl">
            <p className="text-xs font-semibold uppercase tracking-wide text-primary">
              {isDemo ? "UrbanStyle — Demo Environment" : businessName}
            </p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
              Welcome to Business World Engine
            </h1>
            <p className="mt-2 text-sm text-muted-foreground sm:text-base">
              Simulate your business. Discover hidden risks. Launch with confidence.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              className={buttonVariants()}
              to="/simulations/review"
              state={{ intent: "new" }}
            >
                <Play className="h-4 w-4" />
                Start New Simulation
            </Link>
            <Link className={buttonVariants({ variant: "outline" })} to="/environment">
              Configure Business Environment
              <ArrowRight className="h-4 w-4" />
            </Link>
            {isDemo ? (
              <Link
                className={buttonVariants({ variant: "secondary" })}
                to="/simulations/review"
                state={{ intent: "urbanstyle-demo" }}
              >
                Run UrbanStyle Demo
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : null}
          </div>
        </div>
      </section>

      {onboardingError ? (
        <ErrorState
          title="Unable to load business configuration"
          message={onboardingError.message}
          correlationId={onboardingError instanceof ApiError ? onboardingError.correlationId : null}
          onRetry={retryBusinessData}
        />
      ) : null}
      {retailerError ? (
        <ErrorState
          title="Unable to load UrbanStyle catalog"
          message={retailerError instanceof Error ? retailerError.message : "Retail data could not be loaded."}
          correlationId={retailerError instanceof ApiError ? retailerError.correlationId : null}
          onRetry={retryBusinessData}
        />
      ) : null}

      <section aria-labelledby="business-overview-heading" className="space-y-3">
        <div>
          <h2 id="business-overview-heading" className="text-lg font-semibold">
            Business overview
          </h2>
          <p className="text-sm text-muted-foreground">
            Current configuration and verified activity from your business environment.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <MetricCard
            label="Total Products"
            value={
              !isDemo
                ? "—"
                : productsQuery.isLoading
                  ? "…"
                  : productsQuery.error
                    ? "Unavailable"
                    : products?.length ?? 0
            }
            detail={isDemo ? "Active catalog records" : "Retail catalog is not scoped to this retailer"}
            icon={Package}
          />
          <MetricCard
            label="Sales Channels"
            value={onboardingQuery.isLoading || (isDemo && retailerQuery.isLoading) ? "…" : channelCount}
            detail="Configured ecommerce and store channels"
            icon={Globe}
          />
          <MetricCard
            label="Physical Stores"
            value={
              onboardingQuery.isLoading || (isDemo && retailerQuery.isLoading)
                ? "…"
                : storeCount ?? "Not configured"
            }
            detail="Retail locations in this environment"
            icon={Store}
          />
          <MetricCard
            label="Inventory Model"
            value={
              onboardingQuery.isLoading || (isDemo && retailerQuery.isLoading)
                ? "…"
                : inventory
            }
            detail="Stock allocation across channels"
            icon={Settings2}
          />
          <MetricCard
            label="Previous Simulations"
            value={
              !isDemo
                ? "—"
                : simulationsQuery.isLoading
                  ? "…"
                  : simulationError
                    ? "Unavailable"
                    : demoSimulations.length
            }
            detail={isDemo ? "Saved UrbanStyle runs" : "Simulation records are not retailer-scoped"}
            icon={ClipboardList}
          />
          <MetricCard
            label="Open Critical Findings"
            value={
              !isDemo
                ? "—"
                : simulationsQuery.isLoading
                  ? "…"
                  : simulationError
                    ? "Unavailable"
                    : simulationsQuery.data?.openCriticalFindings ?? 0
            }
            detail="Unresolved critical findings"
            icon={CircleAlert}
          />
        </div>
      </section>

      {!isDemo ? (
        <Alert variant="warning">
          <AlertTitle>Retail data is not yet available for this retailer</AlertTitle>
          <AlertDescription>
            Your saved onboarding profile is shown below. Catalog, inventory, and simulation
            endpoints currently expose UrbanStyle demo data only, so those metrics are withheld
            rather than attributed to your business.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[0.9fr_1.4fr]">
        <Card id="business-environment">
          <CardHeader>
            <CardTitle>Business environment</CardTitle>
            <CardDescription>
              {businessName} · {isDemo ? "Demo environment" : "Saved onboarding configuration"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <div>
              <h3 className="mb-2 text-sm font-medium">Sales channels</h3>
              {onboardingQuery.isLoading ? (
                <LoadingState label="Loading sales channels" />
              ) : (
                <div className="space-y-2">
                  {isDemo
                    ? demoChannels.map((channel) => (
                        <div
                          key={channel.id}
                          className="flex items-center justify-between gap-3 rounded-md border p-3"
                        >
                          <span className="text-sm">
                            {channel.channel_type === "ecommerce"
                              ? "Ecommerce Website"
                              : "Physical Store / POS"}
                            <span className="ml-1 text-muted-foreground">· {channel.name}</span>
                          </span>
                          <Badge variant="success">Demo connected</Badge>
                        </div>
                      ))
                    : onboardingChannels.map((channel) => (
                        <div
                          key={channel}
                          className="flex items-center justify-between gap-3 rounded-md border p-3"
                        >
                          <span className="text-sm">
                            {channel === "ecommerce"
                              ? "Ecommerce Website"
                              : channel === "physical_retail"
                                ? "Physical Store"
                                : channel.replaceAll("_", " ")}
                          </span>
                          <Badge variant="outline">Configured</Badge>
                        </div>
                      ))}
                  {!isDemo && onboardingChannels.length === 0 ? (
                    <p className="text-sm text-muted-foreground">No sales channels configured.</p>
                  ) : null}
                </div>
              )}
            </div>
            <div>
              <h3 className="mb-2 text-sm font-medium">Business systems</h3>
              {integrationSystems.length ? (
                <ul className="space-y-2">
                  {integrationSystems.map((system) => (
                    <li
                      key={system.key}
                      className="flex items-center justify-between gap-3 text-sm"
                      title={system.detail}
                    >
                      <span>{system.label}</span>
                      <IntegrationBadge state={system.state} />
                    </li>
                  ))}
                </ul>
              ) : onboardingQuery.isLoading ? (
                <LoadingState label="Loading business system status" />
              ) : (
                <p className="text-sm text-muted-foreground">
                  Integration status is unavailable until business setup is loaded.
                </p>
              )}
            </div>
            <Link
              className={buttonVariants({ size: "sm", variant: "outline" })}
              to="/environment"
            >
              View business environment
            </Link>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <CardTitle>Recent simulations</CardTitle>
                <CardDescription>Saved runs and their current deterministic verdict.</CardDescription>
              </div>
              <Link
                className={buttonVariants({ size: "sm", variant: "outline" })}
                to="/simulations"
              >
                View all simulations
              </Link>
            </div>
          </CardHeader>
          <CardContent>
            {!isDemo ? (
              <EmptyState
                title="Simulation history is unavailable"
                description="Simulation data is currently available only for the UrbanStyle demo environment."
              />
            ) : simulationsQuery.isLoading ? (
              <LoadingState label="Loading recent UrbanStyle simulations" />
            ) : simulationError ? (
              <ErrorState
                title="Unable to load simulation history"
                message={simulationError.message}
                correlationId={simulationError instanceof ApiError ? simulationError.correlationId : null}
                onRetry={() => void simulationsQuery.refetch()}
              />
            ) : demoSimulations.length === 0 ? (
              <EmptyState
                title="No simulations yet"
                description="Start a demo run to exercise the preconfigured UrbanStyle business, campaign defaults, and shopper cohort."
                action={
                  <Link
                    className={buttonVariants({ size: "sm" })}
                    to="/simulations/review"
                    state={{ intent: "urbanstyle-demo" }}
                  >
                      <Play className="h-4 w-4" />
                      Run UrbanStyle Demo
                  </Link>
                }
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[650px] text-left text-sm">
                  <thead className="border-b text-xs text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-3 font-medium">Simulation</th>
                      <th className="py-2 pr-3 font-medium">Campaign</th>
                      <th className="py-2 pr-3 font-medium">Date</th>
                      <th className="py-2 pr-3 font-medium">Shoppers</th>
                      <th className="py-2 pr-3 font-medium">Issues</th>
                      <th className="py-2 pr-3 font-medium">Verdict</th>
                      <th className="py-2 font-medium">Report</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {demoSimulations.slice(0, 5).map((simulation) => {
                      const campaignName =
                        campaignsQuery.data?.find(
                          (campaign) => campaign.id === simulation.campaign_id
                        )?.name ?? simulation.campaign_id;
                      return (
                        <tr key={simulation.id}>
                          <td className="py-3 pr-3 font-medium">{simulation.name}</td>
                          <td className="py-3 pr-3">{campaignName}</td>
                          <td className="py-3 pr-3 whitespace-nowrap">
                            {formatUtcTimestamp(simulation.created_at)}
                          </td>
                          <td className="py-3 pr-3">{simulation.sessions.length}</td>
                          <td className="py-3 pr-3">{simulation.findings.length}</td>
                          <td className="py-3 pr-3">
                            <Badge
                              variant={
                                simulation.verdict?.toUpperCase() === "READY"
                                  ? "success"
                                  : simulation.verdict?.toUpperCase() === "BLOCKED"
                                    ? "destructive"
                                    : "outline"
                              }
                            >
                              {simulationVerdict(simulation.verdict, simulation.status)}
                            </Badge>
                          </td>
                          <td className="py-3">
                            <Link
                              className="font-medium text-primary underline-offset-4 hover:underline"
                              to="/reports"
                              state={{ simulationId: simulation.id }}
                            >
                              View Report
                            </Link>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      <section aria-labelledby="quick-actions-heading" className="space-y-3">
        <div>
          <h2 id="quick-actions-heading" className="text-lg font-semibold">
            Quick actions
          </h2>
          <p className="text-sm text-muted-foreground">Continue configuring and testing your environment.</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
          {[
            { label: "Start New Simulation", to: "/simulations", icon: Play },
            { label: "Manage Products", to: "/products", icon: Package },
            { label: "Create Campaign", to: "/campaigns", icon: ClipboardList },
            { label: "Configure AI Shoppers", to: "/shoppers", icon: Bot },
            { label: "View Findings", to: "/findings", icon: CircleAlert },
          ].map(({ label, to, icon: Icon }) => (
            <Link
              key={label}
              className={buttonVariants({
                variant: "outline",
                className: "h-auto justify-start py-3",
              })}
              to={to}
            >
                <Icon className="h-4 w-4" />
                {label}
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}
