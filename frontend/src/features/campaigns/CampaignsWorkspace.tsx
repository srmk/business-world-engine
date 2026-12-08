import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  LoaderCircle,
  Plus,
  RefreshCw,
  Save,
  Sparkles,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  useCampaignsQuery,
  useProductsQuery,
  useRetailerQuery,
} from "@/hooks/useCatalog";
import {
  createReviewedCampaign,
  understandCampaignPrompt,
  updateReviewedCampaign,
  validateCampaignConfiguration,
} from "@/services/catalogService";
import { ApiError } from "@/services/apiClient";
import type {
  CampaignChannel,
  CampaignSummary,
  CampaignUnderstandingResponse,
  CampaignValidationResponse,
  StructuredCampaignConfig,
} from "@/types/api";

interface CampaignDraft {
  id?: string;
  code?: string;
  name: string;
  description: string;
  startsAt: string;
  endsAt: string;
  config: StructuredCampaignConfig;
}

interface SaveVariables {
  draft: CampaignDraft;
  continueAfterSave: boolean;
}

const CHANNEL_LABELS: Record<CampaignChannel, string> = {
  ecommerce: "Ecommerce website",
  physical_store: "Physical store",
  pos: "POS system",
  marketplace: "Marketplace",
  mobile_app: "Mobile application",
};

const CAMPAIGN_EXAMPLES = [
  "Offer 30% off the biker jacket SKU US-FASH-004 and stack a 30% loyalty coupon URBANLOYALTY30. Only loyalty members may use it in ecommerce and physical stores.",
  "Give 15% off all Denim products with a minimum cart value of INR 2,500. Do not combine other coupons.",
  "Offer INR 500 off Dresses when the cart is at least INR 3,000. Loyalty points are earned and reversed if an order is refunded.",
];

function blankConfig(currency: string, channels: CampaignChannel[]): StructuredCampaignConfig {
  return {
    campaign_name: "",
    discount_type: "percentage",
    discount_value: 0,
    eligible_categories: [],
    eligible_product_skus: [],
    applicable_channels: channels,
    minimum_cart_value: null,
    maximum_discount_amount: null,
    allow_loyalty_coupon: false,
    coupon_code: null,
    coupon_discount_type: null,
    coupon_discount_value: null,
    coupon_eligibility: null,
    coupon_max_uses: null,
    coupon_per_customer_limit: null,
    loyalty_points_enabled: false,
    loyalty_points_earned: 0,
    loyalty_redemption_conditions: "",
    currency,
    minimum_margin_percent: null,
    inventory_validation: true,
    price_validation: true,
    refund_points_reversal: true,
    channel_restrictions: [],
    customer_eligibility: "",
    promotion_priority: 1,
    rule_combinations: [],
  };
}

function asCampaignChannel(value: string): CampaignChannel | null {
  return value in CHANNEL_LABELS ? (value as CampaignChannel) : null;
}

function toLocalDateTime(value: string | null): string {
  return value ? new Date(value).toISOString().slice(0, 16) : "";
}

function toUtcDateTime(value: string): string | null {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? null : parsed.toISOString();
}

function toDraft(
  campaign: CampaignSummary,
  currency: string,
  channels: CampaignChannel[]
): CampaignDraft {
  const config = {
    ...blankConfig(currency, channels),
    ...(campaign.structured_config ?? {}),
  };
  return {
    id: campaign.id,
    code: campaign.code,
    name: campaign.name,
    description: campaign.description,
    startsAt: toLocalDateTime(campaign.starts_at),
    endsAt: toLocalDateTime(campaign.ends_at),
    config: { ...config, campaign_name: campaign.name },
  };
}

function linesToList(value: string): string[] {
  return value
    .split(/\r?\n/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function numberOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "The request failed. Please try again.";
}

function CheckboxList({
  values,
  selected,
  onChange,
  labelFor,
  ariaPrefix,
}: {
  values: string[];
  selected: string[];
  onChange: (value: string) => void;
  labelFor: (value: string) => string;
  ariaPrefix: string;
}) {
  if (!values.length) {
    return <p className="text-sm text-muted-foreground">No options are available from the retailer data.</p>;
  }
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      {values.map((value) => (
        <label key={value} className="flex items-start gap-2 rounded-md border p-2 text-sm">
          <input
            type="checkbox"
            aria-label={`${ariaPrefix} ${value}`}
            checked={selected.includes(value)}
            onChange={() => onChange(value)}
            className="mt-1 accent-primary"
          />
          <span>{labelFor(value)}</span>
        </label>
      ))}
    </div>
  );
}

export function CampaignsWorkspace() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const requestedCampaignId = searchParams.get("campaignId");
  const queryClient = useQueryClient();
  const retailerQuery = useRetailerQuery(Boolean(user));
  const productsQuery = useProductsQuery(Boolean(user));
  const campaignsQuery = useCampaignsQuery(Boolean(user));
  const retailer = retailerQuery.data;
  const currency = retailer?.currency ?? "INR";
  const channels = useMemo(
    () =>
      Array.from(
        new Set(
          (retailer?.stores ?? [])
            .filter((store) => store.is_active)
            .map((store) => asCampaignChannel(store.channel_type))
            .filter((channel): channel is CampaignChannel => channel !== null)
        )
      ),
    [retailer?.stores]
  );
  const products = productsQuery.data ?? [];
  const categories = Array.from(new Set(products.map((product) => product.category))).sort();

  const [draft, setDraft] = useState<CampaignDraft | null>(null);
  const [promptText, setPromptText] = useState("");
  const [understanding, setUnderstanding] = useState<CampaignUnderstandingResponse | null>(null);
  const [validation, setValidation] = useState<CampaignValidationResponse | null>(null);
  const [savedNotice, setSavedNotice] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!draft && retailer && campaignsQuery.data) {
      const campaigns = campaignsQuery.data;
      const initialCampaign =
        (requestedCampaignId
          ? campaigns.find((campaign) => campaign.id === requestedCampaignId)
          : null) ??
        (requestedCampaignId
          ? undefined
          : (user?.is_demo
              ? campaigns.find((campaign) => campaign.code === "WEEKEND-SALE")
              : null) ??
            campaigns.find((campaign) => campaign.status === "draft") ??
            campaigns[0]);
      if (initialCampaign) {
        const initialDraft = toDraft(initialCampaign, currency, channels);
        setDraft(initialDraft);
        setPromptText(initialCampaign.description);
      } else {
        setDraft({
          name: "",
          description: "",
          startsAt: "",
          endsAt: "",
          config: blankConfig(currency, channels),
        });
      }
    }
  }, [
    campaignsQuery.data,
    channels,
    currency,
    draft,
    requestedCampaignId,
    retailer,
    user?.is_demo,
  ]);

  const understandMutation = useMutation({
    mutationFn: (prompt: string) =>
      understandCampaignPrompt({
        prompt,
        campaign_name: draft?.name || undefined,
        currency,
      }),
    onSuccess: (response) => {
      setUnderstanding(response);
      setValidation(null);
      setSavedNotice(null);
      if (response.structured_config && response.parsed_rules) {
        const parsedConfig = response.structured_config;
        setDraft((current) => {
          const base =
            current ??
            ({
              name: "",
              description: "",
              startsAt: "",
              endsAt: "",
              config: blankConfig(currency, channels),
            } satisfies CampaignDraft);
          const nextConfig = {
            ...parsedConfig,
            applicable_channels: parsedConfig.applicable_channels.length
              ? parsedConfig.applicable_channels
              : base.config.applicable_channels,
            currency,
          };
          return {
            ...base,
            name: response.parsed_rules?.campaign_name ?? base.name,
            description: promptText,
            config: {
              ...nextConfig,
              campaign_name: response.parsed_rules?.campaign_name ?? base.name,
            },
          };
        });
      }
    },
  });

  const saveMutation = useMutation({
    mutationFn: ({ draft: value }: SaveVariables) => {
      const payload = {
        name: value.name.trim(),
        description: value.description.trim(),
        starts_at: toUtcDateTime(value.startsAt),
        ends_at: toUtcDateTime(value.endsAt),
        status: "draft" as const,
        structured_config: { ...value.config, campaign_name: value.name.trim() },
      };
      return value.id
        ? updateReviewedCampaign(value.id, payload)
        : createReviewedCampaign(payload);
    },
    onSuccess: (campaign, variables) => {
      const next = toDraft(campaign, currency, channels);
      setDraft(next);
      setPromptText(campaign.description);
      setUnderstanding(null);
      setValidation(null);
      setSavedNotice(`Draft “${campaign.name}” was saved to the retailer campaign catalog.`);
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["campaigns"] });
      if (variables.continueAfterSave) {
        navigate(`/shoppers?campaignId=${encodeURIComponent(campaign.id)}`);
      }
    },
    onError: (error) => {
      setFormError(errorText(error));
    },
  });

  const validateMutation = useMutation({
    mutationFn: () => {
      if (!draft) throw new Error("Campaign details are still loading.");
      return validateCampaignConfiguration({
        ...draft.config,
        campaign_name: draft.name.trim(),
        currency,
      });
    },
    onSuccess: (result) => {
      setValidation(result);
      setFormError(null);
    },
    onError: (error) => setFormError(errorText(error)),
  });

  const isLoading =
    retailerQuery.isLoading || productsQuery.isLoading || campaignsQuery.isLoading || !draft;
  const queryError = retailerQuery.error ?? productsQuery.error ?? campaignsQuery.error;
  const isFetching =
    retailerQuery.isFetching || productsQuery.isFetching || campaignsQuery.isFetching;
  const campaigns = campaignsQuery.data ?? [];

  const refresh = () => {
    void retailerQuery.refetch();
    void productsQuery.refetch();
    void campaignsQuery.refetch();
  };

  const updateDraft = (changes: Partial<CampaignDraft>) => {
    setDraft((current) => (current ? { ...current, ...changes } : current));
    setValidation(null);
    setSavedNotice(null);
    setFormError(null);
  };

  const updateConfig = (changes: Partial<StructuredCampaignConfig>) => {
    setDraft((current) =>
      current
        ? {
            ...current,
            config: { ...current.config, ...changes },
          }
        : current
    );
    setValidation(null);
    setSavedNotice(null);
    setFormError(null);
  };

  const startNewCampaign = () => {
    setDraft({
      name: "",
      description: "",
      startsAt: "",
      endsAt: "",
      config: blankConfig(currency, channels),
    });
    setPromptText("");
    setUnderstanding(null);
    setValidation(null);
    setSavedNotice(null);
    setFormError(null);
  };

  const selectCampaign = (campaignId: string) => {
    const campaign = campaigns.find((item) => item.id === campaignId);
    if (!campaign) {
      startNewCampaign();
      return;
    }
    setDraft(toDraft(campaign, currency, channels));
    setPromptText(campaign.description);
    setUnderstanding(null);
    setValidation(null);
    setSavedNotice(null);
    setFormError(null);
  };

  const handleSave = (continueAfterSave = false) => {
    if (!draft?.name.trim()) {
      setFormError("Enter a campaign name before saving.");
      return;
    }
    if (!draft.description.trim()) {
      setFormError("Enter a campaign description before saving.");
      return;
    }
    if (!draft.config.applicable_channels.length) {
      setFormError("Select at least one applicable channel before saving.");
      return;
    }
    saveMutation.mutate({ draft, continueAfterSave });
  };

  if (isLoading) {
    return <LoadingState label="Loading retailer campaigns, channels, and products" />;
  }
  if (queryError || !retailer) {
    return (
      <ErrorState
        title="Unable to load the retailer campaign workspace"
        message={errorText(queryError ?? new Error("Retailer data is unavailable."))}
        correlationId={queryError instanceof ApiError ? queryError.correlationId : null}
        onRetry={refresh}
      />
    );
  }

  const config = draft.config;
  const toggleArrayValue = (
    selected: string[],
    value: string,
    update: (next: string[]) => void
  ) => {
    update(selected.includes(value) ? selected.filter((item) => item !== value) : [...selected, value]);
  };
  const productLabel = (sku: string) => {
    const product = products.find((item) => item.sku === sku);
    return product ? `${product.name} (${product.sku})` : sku;
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Campaign Builder</h1>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Create a campaign and test how it behaves across your retail channels before launch.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Badge variant="outline">{retailer.name}</Badge>
            <Badge variant={user?.is_demo ? "warning" : "secondary"}>
              {user?.is_demo ? "Demo Environment" : `${retailer.status} environment`}
            </Badge>
            <span className="text-xs text-muted-foreground">Currency: {currency}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <select
            aria-label="Saved campaign"
            value={draft.id ?? ""}
            onChange={(event) => selectCampaign(event.target.value)}
            className="h-9 max-w-64 rounded-md border bg-background px-3 text-sm"
          >
            <option value="">New campaign</option>
            {campaigns.map((campaign) => (
              <option key={campaign.id} value={campaign.id}>
                {campaign.name} · {campaign.status}
              </option>
            ))}
          </select>
          <Button variant="outline" size="sm" onClick={startNewCampaign}>
            <Plus className="h-4 w-4" />
            New
          </Button>
          <Button variant="outline" size="sm" onClick={refresh} disabled={isFetching}>
            <RefreshCw className={`h-4 w-4 ${isFetching ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            Describe your campaign
          </CardTitle>
          <CardDescription>
            Gemini proposes structured rules for review. It does not validate campaign safety or
            change prices or inventory.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <textarea
            aria-label="Campaign description prompt"
            rows={4}
            value={promptText}
            onChange={(event) => {
              setPromptText(event.target.value);
              setUnderstanding(null);
            }}
            placeholder="Describe your campaign. Example: Run a weekend sale with 30% off selected products and an additional loyalty coupon for eligible customers."
            className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          />
          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => understandMutation.mutate(promptText)}
              disabled={understandMutation.isPending || promptText.trim().length < 3}
            >
              <Sparkles className="h-4 w-4" />
              {understandMutation.isPending ? "Generating…" : "Generate Campaign"}
            </Button>
            <Button
              variant="outline"
              onClick={() => {
                setPromptText("");
                setUnderstanding(null);
              }}
            >
              Clear
            </Button>
          </div>
          <div className="flex flex-wrap gap-2" aria-label="Example campaign suggestions">
            {CAMPAIGN_EXAMPLES.map((example, index) => (
              <button
                type="button"
                key={example}
                onClick={() => {
                  setPromptText(example);
                  setUnderstanding(null);
                }}
                className="rounded-full border px-3 py-1.5 text-left text-xs text-muted-foreground transition-colors hover:bg-muted"
              >
                Example {index + 1}
              </button>
            ))}
          </div>

          {understandMutation.isPending ? (
            <div className="rounded-lg border bg-muted/20 p-4" aria-live="polite" aria-busy="true">
              <p className="mb-3 flex items-center gap-2 text-sm font-medium">
                <LoaderCircle className="h-4 w-4 animate-spin" />
                Gemini request in progress
              </p>
              <ol className="grid gap-2 text-sm sm:grid-cols-3">
                {[
                  "Understanding campaign rules...",
                  "Structuring promotions...",
                  "Preparing campaign configuration...",
                ].map((stage, index) => (
                  <li
                    key={stage}
                    className={`rounded-md border p-2 ${
                      index === 0 ? "border-primary/40 bg-primary/5" : "text-muted-foreground"
                    }`}
                  >
                    {stage}
                  </li>
                ))}
              </ol>
              <p className="mt-2 text-xs text-muted-foreground">
                The backend returns one validated response; no stage is marked complete until it
                succeeds.
              </p>
            </div>
          ) : null}

          {understandMutation.error ? (
            <Alert variant="destructive">
              <AlertTitle>Unable to generate campaign rules</AlertTitle>
              <AlertDescription>{errorText(understandMutation.error)}</AlertDescription>
            </Alert>
          ) : null}
          {understanding ? (
            <Alert variant={understanding.clarification_required ? "warning" : "default"}>
              <AlertTitle>
                {understanding.clarification_required
                  ? "Clarification required"
                  : "Structured proposal generated"}
              </AlertTitle>
              <AlertDescription>
                <p>
                  Provider: {understanding.provider} · Model: {understanding.model}
                </p>
                {understanding.clarification_questions.length ? (
                  <ul className="mt-2 list-disc space-y-1 pl-5">
                    {understanding.clarification_questions.map((question) => (
                      <li key={question}>{question}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1">
                    Review and edit every field below before saving. Generation is not a safety
                    approval.
                  </p>
                )}
              </AlertDescription>
            </Alert>
          ) : null}
        </CardContent>
      </Card>

      {formError ? (
        <Alert variant="destructive">
          <AlertTitle>Campaign action could not be completed</AlertTitle>
          <AlertDescription>{formError}</AlertDescription>
        </Alert>
      ) : null}
      {savedNotice ? (
        <Alert>
          <CheckCircle2 className="h-4 w-4 text-emerald-600" />
          <AlertTitle>Draft saved</AlertTitle>
          <AlertDescription>{savedNotice}</AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(300px,0.8fr)]">
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Campaign details</CardTitle>
              <CardDescription>Dates are entered in your local time and stored as UTC.</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="campaign-name">Campaign name</Label>
                <Input
                  id="campaign-name"
                  value={draft.name}
                  onChange={(event) => {
                    updateDraft({ name: event.target.value });
                    updateConfig({ campaign_name: event.target.value });
                  }}
                  maxLength={255}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="campaign-code">Campaign code</Label>
                <Input id="campaign-code" value={draft.code ?? "Assigned when saved"} readOnly />
              </div>
              <div className="space-y-2 sm:col-span-2">
                <Label htmlFor="campaign-description">Description</Label>
                <textarea
                  id="campaign-description"
                  value={draft.description}
                  onChange={(event) => updateDraft({ description: event.target.value })}
                  rows={2}
                  maxLength={4000}
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="campaign-start">Start date and time</Label>
                <Input
                  id="campaign-start"
                  type="datetime-local"
                  value={draft.startsAt}
                  onChange={(event) => updateDraft({ startsAt: event.target.value })}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="campaign-end">End date and time</Label>
                <Input
                  id="campaign-end"
                  type="datetime-local"
                  value={draft.endsAt}
                  onChange={(event) => updateDraft({ endsAt: event.target.value })}
                />
              </div>
              <div className="space-y-2 sm:col-span-2">
                <Label>Applicable channels</Label>
                <CheckboxList
                  values={channels}
                  selected={config.applicable_channels}
                  onChange={(channel) =>
                    toggleArrayValue(config.applicable_channels, channel, (next) =>
                      updateConfig({ applicable_channels: next as CampaignChannel[] })
                    )
                  }
                  labelFor={(channel) => CHANNEL_LABELS[channel as CampaignChannel] ?? channel}
                  ariaPrefix="Applicable channel"
                />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Discount rules</CardTitle>
              <CardDescription>
                Product eligibility is selected from the current backend catalog.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-5">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="discount-type">Discount type</Label>
                  <select
                    id="discount-type"
                    value={config.discount_type}
                    onChange={(event) =>
                      updateConfig({
                        discount_type: event.target.value as StructuredCampaignConfig["discount_type"],
                      })
                    }
                    className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                  >
                    <option value="percentage">Percentage</option>
                    <option value="fixed_amount">Fixed amount</option>
                  </select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="discount-value">
                    {config.discount_type === "percentage" ? "Discount percentage" : `Discount amount (${currency})`}
                  </Label>
                  <Input
                    id="discount-value"
                    type="number"
                    min="0"
                    max={config.discount_type === "percentage" ? "100" : undefined}
                    step="0.01"
                    value={config.discount_value}
                    onChange={(event) =>
                      updateConfig({ discount_value: numberOrNull(event.target.value) ?? 0 })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="minimum-cart">Minimum cart value ({currency})</Label>
                  <Input
                    id="minimum-cart"
                    type="number"
                    min="0"
                    step="0.01"
                    value={config.minimum_cart_value ?? ""}
                    onChange={(event) =>
                      updateConfig({ minimum_cart_value: numberOrNull(event.target.value) })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="maximum-discount">Maximum discount ({currency})</Label>
                  <Input
                    id="maximum-discount"
                    type="number"
                    min="0"
                    step="0.01"
                    value={config.maximum_discount_amount ?? ""}
                    onChange={(event) =>
                      updateConfig({ maximum_discount_amount: numberOrNull(event.target.value) })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="minimum-margin">Minimum margin (%)</Label>
                  <Input
                    id="minimum-margin"
                    type="number"
                    min="0"
                    max="100"
                    step="0.01"
                    value={config.minimum_margin_percent ?? ""}
                    onChange={(event) =>
                      updateConfig({ minimum_margin_percent: numberOrNull(event.target.value) })
                    }
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label>Eligible categories</Label>
                <CheckboxList
                  values={categories}
                  selected={config.eligible_categories}
                  onChange={(category) =>
                    toggleArrayValue(config.eligible_categories, category, (next) =>
                      updateConfig({ eligible_categories: next })
                    )
                  }
                  labelFor={(category) => category}
                  ariaPrefix="Eligible category"
                />
              </div>
              <div className="space-y-2">
                <Label>Eligible products / SKUs</Label>
                <CheckboxList
                  values={products.map((product) => product.sku)}
                  selected={config.eligible_product_skus}
                  onChange={(sku) =>
                    toggleArrayValue(config.eligible_product_skus, sku, (next) =>
                      updateConfig({ eligible_product_skus: next })
                    )
                  }
                  labelFor={productLabel}
                  ariaPrefix="Eligible product"
                />
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Coupon rules</CardTitle>
              <CardDescription>
                Leave coupon value blank when the brief does not specify it; the pre-check will not
                assume a value. Total-use limits are enforced in FIXED mode. Per-customer limits
                and free-text eligibility are saved for review but are not enforced by the current
                simulator.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="coupon-code">Coupon code</Label>
                  <Input
                    id="coupon-code"
                    value={config.coupon_code ?? ""}
                    onChange={(event) =>
                      updateConfig({ coupon_code: event.target.value || null })
                    }
                    maxLength={64}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="coupon-discount-type">Coupon discount type</Label>
                  <select
                    id="coupon-discount-type"
                    value={config.coupon_discount_type ?? ""}
                    onChange={(event) =>
                      updateConfig({
                        coupon_discount_type:
                          (event.target.value as StructuredCampaignConfig["coupon_discount_type"]) ||
                          null,
                      })
                    }
                    className="h-9 w-full rounded-md border bg-background px-3 text-sm"
                  >
                    <option value="">Not specified</option>
                    <option value="percentage">Percentage</option>
                    <option value="fixed_amount">Fixed amount</option>
                  </select>
                </div>
                <div className="space-y-2">
                  <Label htmlFor="coupon-discount-value">
                    Coupon discount ({config.coupon_discount_type === "percentage" ? "%" : currency})
                  </Label>
                  <Input
                    id="coupon-discount-value"
                    type="number"
                    min="0"
                    max={config.coupon_discount_type === "percentage" ? "100" : undefined}
                    step="0.01"
                    value={config.coupon_discount_value ?? ""}
                    onChange={(event) =>
                      updateConfig({ coupon_discount_value: numberOrNull(event.target.value) })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="coupon-eligibility">Eligibility</Label>
                  <Input
                    id="coupon-eligibility"
                    value={config.coupon_eligibility ?? ""}
                    onChange={(event) =>
                      updateConfig({ coupon_eligibility: event.target.value || null })
                    }
                    maxLength={500}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="coupon-max-uses">Total usage limit</Label>
                  <Input
                    id="coupon-max-uses"
                    type="number"
                    min="1"
                    step="1"
                    value={config.coupon_max_uses ?? ""}
                    onChange={(event) =>
                      updateConfig({ coupon_max_uses: numberOrNull(event.target.value) })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="coupon-customer-limit">Uses per customer</Label>
                  <Input
                    id="coupon-customer-limit"
                    type="number"
                    min="1"
                    step="1"
                    value={config.coupon_per_customer_limit ?? ""}
                    onChange={(event) =>
                      updateConfig({ coupon_per_customer_limit: numberOrNull(event.target.value) })
                    }
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={config.allow_loyalty_coupon}
                  onChange={(event) => updateConfig({ allow_loyalty_coupon: event.target.checked })}
                  className="accent-primary"
                />
                Allow the loyalty coupon to stack with this offer
              </label>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Loyalty rules</CardTitle>
              <CardDescription>
                Loyalty behavior is stored as declarative campaign configuration for simulation review.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={config.loyalty_points_enabled}
                  onChange={(event) =>
                    updateConfig({ loyalty_points_enabled: event.target.checked })
                  }
                  className="accent-primary"
                />
                Loyalty members earn points on eligible purchases
              </label>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="loyalty-points">Points earned per eligible purchase</Label>
                  <Input
                    id="loyalty-points"
                    type="number"
                    min="0"
                    step="1"
                    value={config.loyalty_points_earned}
                    onChange={(event) =>
                      updateConfig({
                        loyalty_points_earned: numberOrNull(event.target.value) ?? 0,
                      })
                    }
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="loyalty-redemption">Redemption conditions</Label>
                  <Input
                    id="loyalty-redemption"
                    value={config.loyalty_redemption_conditions}
                    onChange={(event) =>
                      updateConfig({ loyalty_redemption_conditions: event.target.value })
                    }
                    maxLength={1000}
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={config.refund_points_reversal}
                  onChange={(event) =>
                    updateConfig({ refund_points_reversal: event.target.checked })
                  }
                  className="accent-primary"
                />
                Reverse loyalty points when an eligible purchase is refunded
              </label>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Additional conditions</CardTitle>
              <CardDescription>
                These conditions are preserved with the campaign. SKU/category eligibility,
                minimum cart value, customer eligibility, channel restrictions, and rule
                combinations are review metadata and are not currently executable simulator
                predicates.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label>Channel restrictions</Label>
                <CheckboxList
                  values={channels}
                  selected={config.channel_restrictions}
                  onChange={(channel) =>
                    toggleArrayValue(config.channel_restrictions, channel, (next) =>
                      updateConfig({ channel_restrictions: next as CampaignChannel[] })
                    )
                  }
                  labelFor={(channel) => CHANNEL_LABELS[channel as CampaignChannel] ?? channel}
                  ariaPrefix="Restricted channel"
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-2">
                  <Label htmlFor="customer-eligibility">Customer eligibility</Label>
                  <Input
                    id="customer-eligibility"
                    value={config.customer_eligibility}
                    onChange={(event) =>
                      updateConfig({ customer_eligibility: event.target.value })
                    }
                    maxLength={1000}
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="promotion-priority">Promotion priority</Label>
                  <Input
                    id="promotion-priority"
                    type="number"
                    min="1"
                    max="1000"
                    step="1"
                    value={config.promotion_priority}
                    onChange={(event) =>
                      updateConfig({
                        promotion_priority: numberOrNull(event.target.value) ?? 1,
                      })
                    }
                  />
                </div>
              </div>
              <div className="space-y-2">
                <Label htmlFor="rule-combinations">Rule combinations (one per line)</Label>
                <textarea
                  id="rule-combinations"
                  rows={3}
                  value={config.rule_combinations.join("\n")}
                  onChange={(event) =>
                    updateConfig({ rule_combinations: linesToList(event.target.value) })
                  }
                  className="w-full rounded-md border bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                />
              </div>
            </CardContent>
          </Card>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              <Button
                variant="outline"
                onClick={() => validateMutation.mutate()}
                disabled={validateMutation.isPending}
              >
                {validateMutation.isPending ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" />
                )}
                Validate Configuration
              </Button>
              <Button
                variant="outline"
                onClick={() => handleSave(false)}
                disabled={saveMutation.isPending}
              >
                <Save className="h-4 w-4" />
                {saveMutation.isPending ? "Saving…" : "Save Draft"}
              </Button>
            </div>
            <Button onClick={() => handleSave(true)} disabled={saveMutation.isPending}>
              Continue to AI Shoppers
              <ArrowRight className="h-4 w-4" />
            </Button>
          </div>
          {validation?.risks.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              No risks were returned by this pre-check. This is not a safety approval; a simulation
              is still required.
            </p>
          ) : null}
        </div>

        <aside className="space-y-6">
          <Card className="border-amber-500/30">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-amber-600" />
                Potential Campaign Risks
              </CardTitle>
              <CardDescription>
                Deterministic pre-check based on current rules and catalog. It is not a launch
                verdict.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {!validation ? (
                <div className="rounded-md border border-dashed p-3 text-sm text-muted-foreground">
                  Validate the current configuration to check stacking, retailer channels, loyalty
                  reversal, and discounted prices against product cost.
                </div>
              ) : (
                <>
                  <Badge variant="outline">
                    {validation.evaluated_product_count} catalog products evaluated
                  </Badge>
                  {validation.risks.length ? (
                    validation.risks.map((risk) => (
                      <div key={risk.code} className="rounded-md border p-3">
                        <div className="mb-1 flex items-center justify-between gap-2">
                          <Badge
                            variant={
                              risk.severity === "critical"
                                ? "destructive"
                                : risk.severity === "warning"
                                  ? "warning"
                                  : "secondary"
                            }
                          >
                            {risk.severity}
                          </Badge>
                          <span className="font-mono text-[10px] text-muted-foreground">
                            {risk.code}
                          </span>
                        </div>
                        <p className="text-sm font-medium">{risk.message}</p>
                        <p className="mt-1 text-xs text-muted-foreground">{risk.basis}</p>
                      </div>
                    ))
                  ) : (
                    <div className="rounded-md border p-3 text-sm">
                      No potential risks were found by this pre-check.
                    </div>
                  )}
                  <p className="text-xs text-muted-foreground">
                    These are configuration-level signals only. The simulation engine determines
                    actual outcomes and the readiness engine independently determines the final
                    verdict.
                  </p>
                </>
              )}
            </CardContent>
          </Card>

          {validation?.checks.length ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Configuration checks</CardTitle>
              </CardHeader>
              <CardContent>
                <ul className="space-y-2 text-xs text-muted-foreground">
                  {validation.checks.map((check) => (
                    <li key={check} className="flex gap-2">
                      <CircleAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      {check}
                    </li>
                  ))}
                </ul>
                <Badge variant="outline" className="mt-3">
                  Safety verdict: {validation.safety_verdict.replace("_", " ")}
                </Badge>
              </CardContent>
            </Card>
          ) : null}
        </aside>
      </div>

      {saveMutation.error || validateMutation.error ? (
        <Alert variant="destructive">
          <AlertTitle>Backend request failed</AlertTitle>
          <AlertDescription>
            {errorText(saveMutation.error ?? validateMutation.error)}
          </AlertDescription>
        </Alert>
      ) : null}
    </div>
  );
}
