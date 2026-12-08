import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Eye, RefreshCw } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/services/apiClient";
import { fetchShopperPopulationConfiguration } from "@/services/catalogService";
import { fetchSimulations } from "@/services/simulationService";
import type { SimulationSummary } from "@/types/api";
import { formatUtcTimestamp } from "@/utils/format";

function verdictVariant(verdict: string | null) {
  if (verdict?.toUpperCase() === "READY") return "success";
  if (verdict?.toUpperCase() === "BLOCKED") return "destructive";
  if (verdict?.toUpperCase() === "INCONCLUSIVE") return "warning";
  return "outline";
}

export function SimulationsWorkspace() {
  const { user } = useAuth();
  const isDemo = Boolean(user?.is_demo);
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const campaignId = searchParams.get("campaignId") ?? undefined;
  const simulationsQuery = useQuery({
    queryKey: ["simulations"],
    queryFn: fetchSimulations,
    enabled: isDemo,
  });
  const populationQuery = useQuery({
    queryKey: ["shopper-population"],
    queryFn: fetchShopperPopulationConfiguration,
    enabled: isDemo,
  });
  const simulations = simulationsQuery.data ?? [];
  const refresh = () => void simulationsQuery.refetch();
  const openReview = () =>
    navigate(
      `/simulations/review${campaignId ? `?campaignId=${encodeURIComponent(campaignId)}` : ""}`
    );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Simulations</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Run virtual shopper journeys against an isolated retailer simulation environment.
          </p>
        </div>
        {isDemo ? (
          <Button onClick={openReview}>
            <ArrowRight className="h-4 w-4" />
            Review Simulation
          </Button>
        ) : null}
      </div>

      {!isDemo ? (
        <Alert variant="warning">
          <AlertTitle>Simulation execution is not available for this retailer yet</AlertTitle>
          <AlertDescription>
            The current simulation API is backed by the UrbanStyle demo business and is not
            tenant-scoped. No simulation data or actions are exposed for this account.
          </AlertDescription>
        </Alert>
      ) : (
        <>
          <Card>
            <CardHeader>
              <CardTitle>UrbanStyle demo run</CardTitle>
              <CardDescription>
                Review the saved campaign, product catalog, and shopper population before launching
                in the isolated simulation environment. A selected campaign runs in VULNERABLE mode
                against the Digital Twin; no production retailer systems are written.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap items-center justify-between gap-3">
              <div className="text-sm text-muted-foreground">
                {populationQuery.data?.total_shoppers ?? 20} shoppers · deterministic rules ·
                demo data only
              </div>
              <Button
                variant="outline"
                onClick={refresh}
                disabled={simulationsQuery.isFetching}
              >
                <RefreshCw className={`h-4 w-4 ${simulationsQuery.isFetching ? "animate-spin" : ""}`} />
                Refresh runs
              </Button>
            </CardContent>
          </Card>

          {simulationsQuery.isLoading ? (
            <LoadingState label="Loading UrbanStyle simulation history" />
          ) : simulationsQuery.error ? (
            <ErrorState
              title="Unable to load simulation history"
              message={simulationsQuery.error.message}
              correlationId={
                simulationsQuery.error instanceof ApiError
                  ? simulationsQuery.error.correlationId
                  : null
              }
              onRetry={refresh}
            />
          ) : simulations.length === 0 ? (
            <EmptyState
              title="No simulations have been run"
              description="Review the saved business, campaign, and shopper configuration before creating the first run."
              action={<Button onClick={openReview}>Review Simulation</Button>}
            />
          ) : (
            <Card>
              <CardHeader>
                <CardTitle>Simulation history ({simulations.length})</CardTitle>
                <CardDescription>Runs are listed from newest to oldest by the backend.</CardDescription>
              </CardHeader>
              <CardContent className="overflow-x-auto">
                <table className="w-full min-w-[640px] text-left text-sm">
                  <thead className="border-b text-xs text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-3 font-medium">Name</th>
                      <th className="py-2 pr-3 font-medium">Created</th>
                      <th className="py-2 pr-3 font-medium">Shoppers</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 font-medium">Verdict</th>
                      <th className="py-2 font-medium">Activity</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {simulations.map((simulation: SimulationSummary) => (
                      <tr key={simulation.id}>
                        <td className="py-3 pr-3 font-medium">{simulation.name}</td>
                        <td className="py-3 pr-3 whitespace-nowrap">
                          {formatUtcTimestamp(simulation.created_at)}
                        </td>
                        <td className="py-3 pr-3">{simulation.sessions.length}</td>
                        <td className="py-3 pr-3">
                          <Badge variant="outline">{simulation.status}</Badge>
                        </td>
                        <td className="py-3">
                          <Badge variant={verdictVariant(simulation.verdict)}>
                            {simulation.verdict ?? "Pending"}
                          </Badge>
                        </td>
                        <td className="py-3">
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => navigate(`/simulations/${simulation.id}/live`)}
                          >
                            <Eye className="h-3.5 w-3.5" />
                            View activity
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
