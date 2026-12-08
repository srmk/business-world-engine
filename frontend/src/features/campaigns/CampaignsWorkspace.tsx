import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Globe, HelpCircle, Layers, Package, RefreshCw, Sparkles, Store } from "lucide-react";
import { useState } from "react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import {
  useCampaignsQuery,
  useProductsQuery,
  useRetailerQuery,
  useSharedInventoryQuery,
} from "@/hooks/useCatalog";
import { ApiError } from "@/services/apiClient";
import { createReviewedCampaign, understandCampaignPrompt } from "@/services/catalogService";
import type { CampaignUnderstandingResponse } from "@/types/api";

const SAMPLE_PROMPT =
  "Weekend Sale: 30% off selected jackets with an additional loyalty coupon. Customers earn loyalty points for eligible purchases.";

export function CampaignsWorkspace() {
  const queryClient = useQueryClient();
  const retailerQuery = useRetailerQuery();
  const productsQuery = useProductsQuery();
  const inventoryQuery = useSharedInventoryQuery();
  const campaignsQuery = useCampaignsQuery();

  const [promptText, setPromptText] = useState(SAMPLE_PROMPT);
  const [reviewed, setReviewed] = useState<CampaignUnderstandingResponse | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);

  const understandMutation = useMutation({
    mutationFn: (prompt: string) =>
      understandCampaignPrompt({
        prompt,
        currency: retailerQuery.data?.currency ?? "INR",
      }),
    onSuccess: (res) => {
      setReviewed(res);
      setSavedNotice(null);
    },
  });

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!reviewed?.parsed_rules || !reviewed.structured_config) {
        throw new Error("Parse valid campaign rules before saving.");
      }
      return createReviewedCampaign({
        name: reviewed.parsed_rules.campaign_name,
        description: promptText,
        status: "draft",
        structured_config: reviewed.structured_config,
      });
    },
    onSuccess: (created) => {
      setSavedNotice(`Saved campaign "${created.name}" (${created.code}) to SQLite.`);
      setReviewed(null);
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
    },
  });

  const isLoading =
    retailerQuery.isLoading ||
    productsQuery.isLoading ||
    inventoryQuery.isLoading ||
    campaignsQuery.isLoading;
  const isFetching =
    retailerQuery.isFetching ||
    productsQuery.isFetching ||
    inventoryQuery.isFetching ||
    campaignsQuery.isFetching;
  const queryError =
    retailerQuery.error ??
    productsQuery.error ??
    inventoryQuery.error ??
    campaignsQuery.error;

  const handleRefresh = () => {
    void retailerQuery.refetch();
    void productsQuery.refetch();
    void inventoryQuery.refetch();
    void campaignsQuery.refetch();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Campaigns &amp; Business Policy Studio
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Live SQLite retailer catalog, shared omnichannel inventory, and Gemini campaign rules.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={handleRefresh} disabled={isFetching}>
          <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
          Refresh Catalog
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            Gemini Campaign Understanding Agent (Review Before Saving)
          </CardTitle>
          <CardDescription>
            Describe a campaign in plain English. Gemini extracts Pydantic-validated rules or
            requests clarification before persisting to SQLite.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="campaign-plain-english">Plain-English Campaign Brief</Label>
            <textarea
              id="campaign-plain-english"
              rows={3}
              value={promptText}
              onChange={(e) => setPromptText(e.target.value)}
              className="w-full rounded-md border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              placeholder="e.g. Weekend Sale: 30% off selected jackets with an additional loyalty coupon..."
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              onClick={() => understandMutation.mutate(promptText)}
              disabled={understandMutation.isPending || promptText.trim().length < 3}
            >
              {understandMutation.isPending ? "Analyzing..." : "Parse Rules for Review"}
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setPromptText(SAMPLE_PROMPT);
                setReviewed(null);
              }}
            >
              Load Weekend Sale Example
            </Button>
          </div>

          {understandMutation.error ? (
            <Alert variant="destructive">
              <AlertTitle>Unable to analyze campaign brief</AlertTitle>
              <AlertDescription>
                {understandMutation.error instanceof Error
                  ? understandMutation.error.message
                  : "Campaign analysis failed."}
              </AlertDescription>
            </Alert>
          ) : null}

          {savedNotice ? (
            <Alert>
              <CheckCircle2 className="h-4 w-4 text-emerald-600" />
              <AlertTitle>Campaign Saved</AlertTitle>
              <AlertDescription>{savedNotice}</AlertDescription>
            </Alert>
          ) : null}

          {reviewed?.clarification_required ? (
            <Alert>
              <HelpCircle className="h-4 w-4 text-amber-600" />
              <AlertTitle>Clarification Required Before Saving</AlertTitle>
              <AlertDescription className="mt-2 space-y-1">
                <p>
                  The input was ambiguous in: {reviewed.ambiguous_fields.join(", ")}. Specify:
                </p>
                <ul className="list-disc pl-5 text-xs">
                  {reviewed.clarification_questions.map((q) => (
                    <li key={q}>{q}</li>
                  ))}
                </ul>
              </AlertDescription>
            </Alert>
          ) : null}

          {reviewed && !reviewed.clarification_required && reviewed.parsed_rules ? (
            <div className="space-y-3 rounded-lg border bg-muted/20 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-sm font-semibold">
                    Reviewed Rules: {reviewed.parsed_rules.campaign_name}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Provider: {reviewed.provider} ({reviewed.model})
                  </p>
                </div>
                <Button
                  size="sm"
                  onClick={() => saveMutation.mutate()}
                  disabled={saveMutation.isPending}
                >
                  {saveMutation.isPending ? "Saving..." : "Confirm & Save Campaign"}
                </Button>
              </div>

              <div className="grid gap-3 text-xs sm:grid-cols-2 lg:grid-cols-3">
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Discount:</span>{" "}
                  <span className="font-mono font-semibold">
                    {reviewed.parsed_rules.discount_type === "percentage"
                      ? `${reviewed.parsed_rules.discount_percentage ?? 0}% off`
                      : `${reviewed.parsed_rules.currency} ${reviewed.parsed_rules.discount_amount ?? 0} off`}
                  </span>
                </div>
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Eligible Categories:</span>{" "}
                  <span className="font-medium">
                    {reviewed.parsed_rules.eligible_products_categories.join(", ") || "All"}
                  </span>
                </div>
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Coupon Stacking:</span>{" "}
                  <Badge variant={reviewed.parsed_rules.coupon_stacking_allowed ? "warning" : "success"}>
                    {reviewed.parsed_rules.coupon_stacking_allowed ? "Allowed" : "Disallowed"}
                  </Badge>
                </div>
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Loyalty Points:</span>{" "}
                  <Badge variant={reviewed.parsed_rules.loyalty_eligible ? "success" : "secondary"}>
                    {reviewed.parsed_rules.loyalty_eligible ? "Eligible" : "Excluded"}
                  </Badge>
                </div>
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Purchase Conditions:</span>{" "}
                  <span>{reviewed.parsed_rules.purchase_conditions.join("; ") || "None"}</span>
                </div>
                <div className="rounded bg-background p-2.5">
                  <span className="text-muted-foreground">Restrictions:</span>{" "}
                  <span>{reviewed.parsed_rules.campaign_restrictions.join("; ") || "None"}</span>
                </div>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {isLoading ? (
        <LoadingState label="Loading UrbanStyle retailer, shared inventory, and campaign rules" />
      ) : queryError ? (
        <ErrorState
          title="Unable to load retailer catalog from SQLite"
          message={
            queryError instanceof Error
              ? queryError.message
              : "Failed to fetch retailer catalog from /api/v1."
          }
          correlationId={queryError instanceof ApiError ? queryError.correlationId : null}
          onRetry={handleRefresh}
        />
      ) : !retailerQuery.data ? (
        <EmptyState
          title="No retailer seeded"
          description="Run database initialization and seeding on the backend to populate UrbanStyle."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-3">
            <Card>
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-base">{retailerQuery.data.name}</CardTitle>
                  <Badge variant="success">{retailerQuery.data.currency}</Badge>
                </div>
                <CardDescription>{retailerQuery.data.industry}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-1.5 text-sm">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Shared Inventory</span>
                  <Badge variant={retailerQuery.data.shared_inventory_enabled ? "success" : "secondary"}>
                    {retailerQuery.data.shared_inventory_enabled ? "ENABLED" : "DISABLED"}
                  </Badge>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Channels</span>
                  <span className="font-mono text-xs">
                    {retailerQuery.data.ecommerce_count} Web •{" "}
                    {retailerQuery.data.physical_store_count} Store
                  </span>
                </div>
              </CardContent>
            </Card>

            {(retailerQuery.data.stores ?? []).map((store) => (
              <Card key={store.id}>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between">
                    <CardTitle className="flex items-center gap-2 text-base">
                      {store.channel_type === "ecommerce" ? (
                        <Globe className="h-4 w-4 text-primary" />
                      ) : (
                        <Store className="h-4 w-4 text-primary" />
                      )}
                      {store.name}
                    </CardTitle>
                    <Badge variant="outline">{store.channel_type}</Badge>
                  </div>
                  <CardDescription className="font-mono text-xs">{store.code}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-1 text-xs text-muted-foreground">
                  <p>
                    Location: {store.city ?? "N/A"}, {store.state ?? ""} ({store.country})
                  </p>
                  <p>Timezone: {store.timezone}</p>
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Layers className="h-4 w-4 text-primary" />
                Active &amp; Draft Campaigns ({campaignsQuery.data?.length ?? 0})
              </CardTitle>
              <CardDescription>
                Persisted campaign rules governing pricing floors, coupon stacking, and stock locks.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {(campaignsQuery.data ?? []).map((campaign) => (
                <div key={campaign.id} className="rounded-lg border p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-semibold">{campaign.name}</p>
                      <p className="text-xs text-muted-foreground">{campaign.description}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant="outline">{campaign.status}</Badge>
                      <Badge variant="outline">Max Disc {campaign.max_discount_pct}%</Badge>
                      <Badge variant="outline">Min Margin {campaign.min_margin_floor_pct}%</Badge>
                      <Badge variant={campaign.allow_stacking ? "warning" : "success"}>
                        {campaign.allow_stacking ? "Stacking Allowed" : "No Stacking"}
                      </Badge>
                    </div>
                  </div>
                  <div className="mt-3 grid gap-2 sm:grid-cols-3">
                    {campaign.rules.map((rule) => (
                      <div key={rule.id} className="rounded bg-muted/40 p-2.5 text-xs">
                        <p className="font-mono font-semibold">{rule.rule_code}</p>
                        <p className="mt-1 text-muted-foreground">{rule.description}</p>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Package className="h-4 w-4 text-primary" />
                UrbanStyle Catalog &amp; Shared Inventory ({productsQuery.data?.length ?? 0} SKUs)
              </CardTitle>
              <CardDescription>
                Shared omnichannel stock pool synchronized across {retailerQuery.data.name}{" "}
                ecommerce and physical store ({retailerQuery.data.currency}).
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">SKU</th>
                    <th className="py-2 pr-3">Product</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Cost</th>
                    <th className="py-2 pr-3">Min / Max</th>
                    <th className="py-2 pr-3">Current</th>
                    <th className="py-2 pr-3">Shared Stock</th>
                    <th className="py-2">Loyalty</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {(productsQuery.data ?? []).map((prod) => {
                    const inv = (inventoryQuery.data ?? []).find(
                      (i) => i.product_id === prod.id
                    );
                    return (
                      <tr key={prod.id}>
                        <td className="py-2 pr-3 font-mono font-semibold">{prod.sku}</td>
                        <td className="py-2 pr-3">
                          <div className="font-medium">{prod.name}</div>
                          <div className="text-[11px] text-muted-foreground">
                            {prod.description}
                          </div>
                        </td>
                        <td className="py-2 pr-3">{prod.category}</td>
                        <td className="py-2 pr-3 font-mono">₹{prod.cost_price}</td>
                        <td className="py-2 pr-3 font-mono">
                          ₹{prod.minimum_permitted_price} – ₹{prod.maximum_permitted_price}
                        </td>
                        <td className="py-2 pr-3 font-mono font-semibold">
                          ₹{prod.current_selling_price}
                        </td>
                        <td className="py-2 pr-3">
                          <Badge variant={prod.available_inventory <= 3 ? "warning" : "outline"}>
                            {inv ? `${inv.available_quantity} shared` : prod.available_inventory}
                          </Badge>
                        </td>
                        <td className="py-2">
                          <Badge variant={prod.loyalty_eligible ? "success" : "secondary"}>
                            {prod.loyalty_eligible ? "Eligible" : "Excluded"}
                          </Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
