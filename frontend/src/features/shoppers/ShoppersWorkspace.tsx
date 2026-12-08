import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Bot, Play, Save, Sparkles, Users } from "lucide-react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ApiError } from "@/services/apiClient";
import {
  fetchActiveRetailer,
  fetchCampaigns,
  fetchPersonas,
  fetchShopperPopulationConfiguration,
  fetchShoppers,
  generatePersonaCohort,
  saveShopperPopulationConfiguration,
} from "@/services/catalogService";
import type {
  PersonaSummary,
  ShopperPersonaSetting,
  ShopperPersonaType,
  ShopperPopulationConfiguration,
} from "@/types/api";

const PERSONA_DETAILS: Record<
  ShopperPersonaType,
  { title: string; description: string; objective: string }
> = {
  coupon_stacker: {
    title: "Coupon Stacker",
    description: "Tests eligible campaign and loyalty discount combinations.",
    objective: "Identify promotion stacking and margin failures.",
  },
  cross_channel_returner: {
    title: "Cross-Channel Returner",
    description: "Purchases through one channel and tests returns through another.",
    objective: "Check inventory reconciliation and refund behaviour.",
  },
  flash_buyer: {
    title: "Flash Buyer",
    description: "Makes rapid decisions while competing for limited stock.",
    objective: "Exercise reservation and overselling safeguards.",
  },
  normal_shopper: {
    title: "Normal Shopper",
    description: "Browses, applies eligible promotions, and shops normally.",
    objective: "Provide a baseline for typical customer behaviour.",
  },
};

const PERSONA_ORDER: ShopperPersonaType[] = [
  "coupon_stacker",
  "cross_channel_returner",
  "flash_buyer",
  "normal_shopper",
];

function updatePopulation(
  configuration: ShopperPopulationConfiguration,
  personas: ShopperPersonaSetting[]
): ShopperPopulationConfiguration {
  const total = personas.reduce((sum, persona) => sum + persona.shopper_count, 0);
  const ecommerce = Math.min(configuration.channel_distribution.ecommerce, total);
  return {
    ...configuration,
    total_shoppers: total,
    personas,
    channel_distribution: {
      ecommerce,
      physical_store: total - ecommerce,
    },
  };
}

function isValidPopulation(configuration: ShopperPopulationConfiguration): boolean {
  const personaCount = configuration.personas.reduce(
    (sum, persona) => sum + persona.shopper_count,
    0
  );
  const channelCount =
    configuration.channel_distribution.ecommerce +
    configuration.channel_distribution.physical_store;
  const settings = configuration.simulation_settings;
  return (
    Number.isInteger(configuration.total_shoppers) &&
    configuration.total_shoppers >= 1 &&
    configuration.total_shoppers <= 20 &&
    personaCount === configuration.total_shoppers &&
    configuration.personas.every(
      (persona) =>
        Number.isInteger(persona.shopper_count) &&
        persona.shopper_count >= 0 &&
        persona.enabled === (persona.shopper_count > 0) &&
        (persona.shopping_objective === null ||
          persona.shopping_objective.length >= 5)
    ) &&
    new Set(configuration.personas.map((persona) => persona.persona_type)).size === 4 &&
    channelCount === configuration.total_shoppers &&
    Number.isInteger(configuration.channel_distribution.ecommerce) &&
    Number.isInteger(configuration.channel_distribution.physical_store) &&
    configuration.channel_distribution.ecommerce >= 0 &&
    configuration.channel_distribution.physical_store >= 0 &&
    Number.isInteger(settings.max_tool_calls_per_shopper) &&
    settings.max_tool_calls_per_shopper >= 1 &&
    settings.max_tool_calls_per_shopper <= 30 &&
    Number.isInteger(settings.concurrency_level) &&
    settings.concurrency_level >= 1 &&
    settings.concurrency_level <= 20 &&
    Number.isInteger(settings.seed)
  );
}

function generatedPersonaForType(
  personas: PersonaSummary[],
  personaType: ShopperPersonaType
): PersonaSummary | undefined {
  return personas.find((persona) => persona.persona_type === personaType);
}

export function ShoppersWorkspace() {
  const { user } = useAuth();
  const hasRetailer = Boolean(user?.retailer_id);
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const campaignId = searchParams.get("campaignId") ?? undefined;
  const [draft, setDraft] = useState<ShopperPopulationConfiguration | null>(null);

  const retailerQuery = useQuery({
    queryKey: ["active-retailer"],
    queryFn: fetchActiveRetailer,
    enabled: hasRetailer,
  });
  const campaignsQuery = useQuery({
    queryKey: ["campaigns"],
    queryFn: fetchCampaigns,
    enabled: hasRetailer && Boolean(campaignId),
  });
  const configurationQuery = useQuery({
    queryKey: ["shopper-population"],
    queryFn: fetchShopperPopulationConfiguration,
    enabled: hasRetailer,
  });
  const personasQuery = useQuery({
    queryKey: ["personas"],
    queryFn: fetchPersonas,
    enabled: hasRetailer,
  });
  const shoppersQuery = useQuery({
    queryKey: ["shoppers"],
    queryFn: fetchShoppers,
    enabled: hasRetailer,
  });

  useEffect(() => {
    if (configurationQuery.data) setDraft(configurationQuery.data);
  }, [configurationQuery.data]);

  const configuration = draft ?? configurationQuery.data;
  const personas = Array.isArray(personasQuery.data) ? personasQuery.data : [];
  const shoppers = Array.isArray(shoppersQuery.data) ? shoppersQuery.data : [];
  const generatedShoppers = shoppers.filter((shopper) => shopper.customer_id.startsWith("CUST-"));
  const hasGeneratedPopulation =
    PERSONA_ORDER.every((type) =>
      personas.some((persona) => persona.persona_type === type)
    ) && generatedShoppers.length >= 20;
  const configuredCount =
    configuration?.personas.reduce((sum, persona) => sum + persona.shopper_count, 0) ?? 0;
  const validPopulation =
    configuration !== undefined && isValidPopulation(configuration);
  const isSaved =
    configuration !== undefined &&
    configurationQuery.data !== undefined &&
    JSON.stringify(configuration) === JSON.stringify(configurationQuery.data);
  const loadError =
    retailerQuery.error ??
    configurationQuery.error ??
    personasQuery.error ??
    shoppersQuery.error ??
    campaignsQuery.error;

  const generateMutation = useMutation({
    mutationFn: async () => {
      const generated = await generatePersonaCohort({ campaign_id: campaignId });
      const currentConfiguration = draft ?? configurationQuery.data;
      const saved =
        currentConfiguration && isValidPopulation(currentConfiguration)
          ? await saveShopperPopulationConfiguration(currentConfiguration)
          : null;
      return { generated, saved };
    },
    onSuccess: async ({ saved }) => {
      if (saved) {
        setDraft(saved);
        queryClient.setQueryData(["shopper-population"], saved);
      }
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["personas"] }),
        queryClient.invalidateQueries({ queryKey: ["shoppers"] }),
      ]);
    },
  });

  const saveMutation = useMutation({
    mutationFn: (nextConfiguration: ShopperPopulationConfiguration) =>
      saveShopperPopulationConfiguration(nextConfiguration),
    onSuccess: async (saved) => {
      setDraft(saved);
      queryClient.setQueryData(["shopper-population"], saved);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["personas"] }),
        queryClient.invalidateQueries({ queryKey: ["shoppers"] }),
      ]);
    },
  });

  const shoppersByPersona = useMemo(() => {
    const counts = new Map<string, number>();
    for (const shopper of generatedShoppers) {
      if (shopper.status === "ready") {
        counts.set(shopper.persona_type, (counts.get(shopper.persona_type) ?? 0) + 1);
      }
    }
    return counts;
  }, [generatedShoppers]);

  function updatePersona(
    personaType: ShopperPersonaType,
    patch: Partial<ShopperPersonaSetting>
  ) {
    if (!configuration) return;
    const nextPersonas = configuration.personas.map((persona) =>
      persona.persona_type === personaType ? { ...persona, ...patch } : persona
    );
    setDraft(updatePopulation(configuration, nextPersonas));
  }

  function updateTotal(total: number) {
    if (!configuration) return;
    const otherTotal = configuration.personas
      .filter((persona) => persona.persona_type !== "normal_shopper")
      .reduce((sum, persona) => sum + persona.shopper_count, 0);
    const normalCount = Math.max(0, Math.trunc(total) - otherTotal);
    updatePersona("normal_shopper", {
      shopper_count: normalCount,
      enabled: normalCount > 0,
    });
  }

  function updateChannelDistribution(channel: "ecommerce" | "physical_store", value: number) {
    if (!configuration) return;
    const total = configuration.total_shoppers;
    const boundedValue = Math.max(0, Math.min(total, Math.trunc(value)));
    setDraft({
      ...configuration,
      channel_distribution:
        channel === "ecommerce"
          ? {
              ecommerce: boundedValue,
              physical_store: total - boundedValue,
            }
          : {
              ecommerce: total - boundedValue,
              physical_store: boundedValue,
            },
    });
  }

  if (
    retailerQuery.isLoading ||
    campaignsQuery.isLoading ||
    configurationQuery.isLoading ||
    personasQuery.isLoading ||
    shoppersQuery.isLoading
  ) {
    return <LoadingState label="Loading retailer and shopper configuration" />;
  }

  if (!hasRetailer) {
    return (
      <div className="space-y-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">AI Shopper Configuration</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Configure virtual customer behaviour across your retail channels.
          </p>
        </div>
        <Alert variant="warning">
          <AlertTitle>Retailer setup required</AlertTitle>
          <AlertDescription>
            Complete retailer onboarding before configuring shopper profiles.
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  if (loadError || !configuration) {
    return (
      <ErrorState
        title="Unable to load shopper configuration"
        message={loadError instanceof Error ? loadError.message : "Shopper configuration is unavailable."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => {
          void retailerQuery.refetch();
          void campaignsQuery.refetch();
          void configurationQuery.refetch();
          void personasQuery.refetch();
          void shoppersQuery.refetch();
        }}
      />
    );
  }

  const saving = saveMutation.isPending || generateMutation.isPending;
  const selectedCampaign = campaignsQuery.data?.find(
    (campaign) => campaign.id === campaignId
  );
  const ecommercePercent =
    configuration.total_shoppers > 0
      ? (configuration.channel_distribution.ecommerce / configuration.total_shoppers) * 100
      : 0;
  const normalShopperCount = configuration.personas.find(
    (persona) => persona.persona_type === "normal_shopper"
  )?.shopper_count ?? 0;
  const otherPersonaCount = configuredCount - normalShopperCount;
  const firstError = generateMutation.error ?? saveMutation.error;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-semibold tracking-tight">
            <Bot className="h-6 w-6 text-primary" />
            AI Shopper Configuration
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Configure virtual customer behaviour across your ecommerce and physical retail
            channels.
          </p>
          <p className="mt-2 text-sm font-medium">
            {retailerQuery.data?.name ?? "Selected retailer"}
            <span className="font-normal text-muted-foreground">
              {" · "}
              {selectedCampaign?.name ??
                (campaignId ? `Campaign ${campaignId}` : "No campaign selected")}
            </span>
          </p>
        </div>
        <Button
          onClick={() => generateMutation.mutate()}
          disabled={saving}
          aria-busy={generateMutation.isPending}
        >
          <Sparkles className="h-4 w-4" />
          {generateMutation.isPending
            ? "Generating and validating..."
            : hasGeneratedPopulation
              ? "Regenerate Shopper Population"
              : "Generate Shopper Population"}
        </Button>
      </div>

      {firstError ? (
        <Alert variant="destructive">
          <AlertTitle>
            {generateMutation.error
              ? "Unable to complete shopper generation and configuration"
              : "Unable to save configuration"}
          </AlertTitle>
          <AlertDescription>{firstError.message}</AlertDescription>
        </Alert>
      ) : null}

      {generateMutation.isPending ? (
        <Alert>
          <AlertTitle>Generating backend-validated shopper profiles</AlertTitle>
          <AlertDescription>
            Gemini profiles are being requested, validated against the supported persona schema,
            and persisted before they can be used in a simulation.
          </AlertDescription>
        </Alert>
      ) : null}

      {campaignId ? (
        <Alert>
          <AlertTitle>Campaign selected</AlertTitle>
          <AlertDescription>
            The selected campaign will be carried forward to simulation review. Shopper
            configuration and business safety validation remain separate.
          </AlertDescription>
        </Alert>
      ) : null}

      {!user?.is_demo ? (
        <Alert variant="warning">
          <AlertTitle>Simulation launch is currently demo-only</AlertTitle>
          <AlertDescription>
            You can generate and save this retailer's shopper configuration, but simulation review
            and execution are not yet enabled for non-demo retailers.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Configured shoppers</CardDescription>
            <CardTitle className="text-2xl">{configuredCount} / 20</CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Within the backend-supported simulation limit.
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Enabled personas</CardDescription>
            <CardTitle className="text-2xl">
              {configuration.personas.filter((persona) => persona.enabled).length} / 4
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            Generated personas are validated by the backend.
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Population status</CardDescription>
            <CardTitle className="text-lg">
              {hasGeneratedPopulation ? "Profiles generated" : "Profiles not generated"}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-muted-foreground">
            {isSaved ? "Configuration saved" : "Unsaved configuration changes"}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Shopper population</CardTitle>
          <CardDescription>
            Choose a total population and allocate it across the four behaviour profiles.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-6 md:grid-cols-2">
          <label className="space-y-2 text-sm font-medium">
            Total shoppers
            <Input
              type="number"
              min={Math.max(1, otherPersonaCount)}
              max={20}
              step={1}
              value={configuration.total_shoppers}
              onChange={(event) => updateTotal(Number(event.target.value))}
              aria-label="Total shoppers"
            />
            <span className="block text-xs font-normal text-muted-foreground">
              Changing the total adjusts the Normal Shopper allocation after the other personas.
            </span>
          </label>
          <div className="space-y-2">
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium">Channel distribution</span>
              <span className="text-muted-foreground">
                {configuration.channel_distribution.ecommerce} online ·{" "}
                {configuration.channel_distribution.physical_store} store
              </span>
            </div>
            <div
              className="flex h-3 overflow-hidden rounded-full bg-muted"
              role="img"
              aria-label={`${configuration.channel_distribution.ecommerce} ecommerce shoppers and ${configuration.channel_distribution.physical_store} physical-store shoppers`}
            >
              <div className="bg-primary" style={{ width: `${ecommercePercent}%` }} />
              <div className="bg-emerald-500" style={{ width: `${100 - ecommercePercent}%` }} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1 text-xs">
                Ecommerce
                <Input
                  type="number"
                  min={0}
                  max={configuration.total_shoppers}
                  value={configuration.channel_distribution.ecommerce}
                  onChange={(event) =>
                    updateChannelDistribution("ecommerce", Number(event.target.value))
                  }
                  aria-label="Ecommerce shopper count"
                />
              </label>
              <label className="space-y-1 text-xs">
                Physical store
                <Input
                  type="number"
                  min={0}
                  max={configuration.total_shoppers}
                  value={configuration.channel_distribution.physical_store}
                  onChange={(event) =>
                    updateChannelDistribution("physical_store", Number(event.target.value))
                  }
                  aria-label="Physical store shopper count"
                />
              </label>
            </div>
            <p className="text-xs text-muted-foreground">
              Both channel allocations always reconcile to the configured total.
            </p>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 xl:grid-cols-2">
        {PERSONA_ORDER.map((personaType) => {
          const setting = configuration.personas.find(
            (persona) => persona.persona_type === personaType
          );
          if (!setting) return null;
          const generated = generatedPersonaForType(personas, personaType);
          const details = PERSONA_DETAILS[personaType];
          const maxCount =
            20 -
            configuration.personas
              .filter((persona) => persona.persona_type !== personaType)
              .reduce((sum, persona) => sum + persona.shopper_count, 0);
          return (
            <Card key={personaType}>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="space-y-1">
                    <CardTitle className="text-base">
                      {generated?.name ?? details.title}
                    </CardTitle>
                    <CardDescription>
                      {generated?.behaviour_description ?? details.description}
                    </CardDescription>
                  </div>
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={setting.enabled}
                      disabled={!setting.enabled && maxCount < 1}
                      onChange={(event) =>
                        updatePersona(personaType, {
                          enabled: event.target.checked,
                          shopper_count: event.target.checked
                            ? Math.min(maxCount, Math.max(1, setting.shopper_count))
                            : 0,
                        })
                      }
                      aria-label={`Enable ${generated?.name ?? details.title}`}
                    />
                    Enabled
                  </label>
                </div>
                {generated ? (
                  <Badge variant={generated.adversarial ? "warning" : "outline"}>
                    Backend-generated profile
                  </Badge>
                ) : null}
              </CardHeader>
              <CardContent className="grid gap-4 sm:grid-cols-2">
                <label className="space-y-1 text-xs font-medium">
                  Number of shoppers
                  <Input
                    type="number"
                    min={setting.enabled ? 1 : 0}
                    max={maxCount}
                    disabled={!setting.enabled}
                    value={setting.shopper_count}
                    onChange={(event) => {
                      const count = Math.max(
                        setting.enabled ? 1 : 0,
                        Math.min(maxCount, Number(event.target.value))
                      );
                      updatePersona(personaType, {
                        shopper_count: count,
                        enabled: count > 0,
                      });
                    }}
                    aria-label={`${generated?.name ?? details.title} shopper count`}
                  />
                </label>
                <label className="space-y-1 text-xs font-medium">
                  Behaviour intensity
                  <select
                    className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    value={setting.behavior_intensity}
                    onChange={(event) =>
                      updatePersona(personaType, {
                        behavior_intensity: event.target.value as ShopperPersonaSetting["behavior_intensity"],
                      })
                    }
                    aria-label={`${generated?.name ?? details.title} intensity`}
                  >
                    <option value="low">Low</option>
                    <option value="medium">Medium</option>
                    <option value="high">High</option>
                  </select>
                </label>
                <label className="space-y-1 text-xs font-medium sm:col-span-2">
                  Preferred channel
                  <select
                    className="h-9 w-full rounded-md border border-input bg-background px-3 text-sm"
                    value={setting.preferred_channel}
                    onChange={(event) =>
                      updatePersona(personaType, {
                        preferred_channel: event.target.value as ShopperPersonaSetting["preferred_channel"],
                      })
                    }
                    aria-label={`${generated?.name ?? details.title} preferred channel`}
                  >
                    <option value="ecommerce">Ecommerce website</option>
                    <option value="physical_store">Physical store</option>
                    <option value="omnichannel">Omnichannel</option>
                  </select>
                </label>
                <label className="space-y-1 text-xs font-medium sm:col-span-2">
                  Shopping objective
                  <textarea
                    className="min-h-20 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
                    maxLength={1000}
                    value={
                      setting.shopping_objective ??
                      generated?.shopping_goal ??
                      details.objective
                    }
                    onChange={(event) =>
                      updatePersona(personaType, {
                        shopping_objective: event.target.value,
                      })
                    }
                    aria-label={`${generated?.name ?? details.title} shopping objective`}
                  />
                </label>
                <div className="text-xs text-muted-foreground sm:col-span-2">
                  {generated?.shopping_goal ?? details.objective}
                  {hasGeneratedPopulation ? (
                    <span className="ml-2">
                      · {shoppersByPersona.get(personaType) ?? 0} currently active
                    </span>
                  ) : null}
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Simulation behaviour</CardTitle>
          <CardDescription>
            Only settings supported by the simulation API are available.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <label className="space-y-1 text-xs font-medium">
            Maximum actions per shopper
            <Input
              type="number"
              min={1}
              max={30}
              value={configuration.simulation_settings.max_tool_calls_per_shopper}
              onChange={(event) =>
                setDraft({
                  ...configuration,
                  simulation_settings: {
                    ...configuration.simulation_settings,
                    max_tool_calls_per_shopper: Number(event.target.value),
                  },
                })
              }
            />
          </label>
          <label className="space-y-1 text-xs font-medium">
            Concurrent shoppers
            <Input
              type="number"
              min={1}
              max={20}
              value={configuration.simulation_settings.concurrency_level}
              onChange={(event) =>
                setDraft({
                  ...configuration,
                  simulation_settings: {
                    ...configuration.simulation_settings,
                    concurrency_level: Number(event.target.value),
                  },
                })
              }
            />
          </label>
          <label className="space-y-1 text-xs font-medium">
            Reproducibility seed
            <Input
              type="number"
              value={configuration.simulation_settings.seed}
              onChange={(event) =>
                setDraft({
                  ...configuration,
                  simulation_settings: {
                    ...configuration.simulation_settings,
                    seed: Number(event.target.value),
                  },
                })
              }
            />
          </label>
          <label className="flex items-center gap-2 self-center text-sm">
            <input
              type="checkbox"
              checked={configuration.simulation_settings.reset_sandbox_state}
              onChange={(event) =>
                setDraft({
                  ...configuration,
                  simulation_settings: {
                    ...configuration.simulation_settings,
                    reset_sandbox_state: event.target.checked,
                  },
                })
              }
            />
            Reset isolated sandbox before each run
          </label>
        </CardContent>
      </Card>

      {!validPopulation ? (
        <Alert variant="warning">
          <AlertTitle>Population totals need attention</AlertTitle>
          <AlertDescription>
            Persona counts and ecommerce/store distribution must each equal the total shopper
            count. Set at least one shopper and keep the total at or below 20.
          </AlertDescription>
        </Alert>
      ) : null}

      <div className="flex flex-wrap justify-end gap-3">
        <Button
          variant="outline"
          onClick={() =>
            document.getElementById("population-preview")?.scrollIntoView({ behavior: "smooth" })
          }
        >
          <Users className="h-4 w-4" />
          Preview Population
        </Button>
        <Button
          variant="outline"
          onClick={() => saveMutation.mutate(configuration)}
          disabled={!validPopulation || !hasGeneratedPopulation || saving || isSaved}
        >
          <Save className="h-4 w-4" />
          {saveMutation.isPending ? "Saving..." : "Save Configuration"}
        </Button>
        <Button
          onClick={() =>
            navigate(
              `/simulations/review${campaignId ? `?campaignId=${encodeURIComponent(campaignId)}` : ""}`
            )
          }
          disabled={
            !user?.is_demo || !hasGeneratedPopulation || !isSaved || !validPopulation
          }
        >
          Continue to Simulation Review
          <ArrowRight className="h-4 w-4" />
        </Button>
      </div>

      {!hasGeneratedPopulation ? (
        <EmptyState
          title="Generate shopper profiles to continue"
          description="Gemini will create structured persona profiles, which the backend validates and persists before simulation."
          action={
            <Button onClick={() => generateMutation.mutate()} disabled={saving}>
              <Sparkles className="h-4 w-4" />
              Generate Shoppers
            </Button>
          }
        />
      ) : null}

      {hasGeneratedPopulation ? (
        <Card id="population-preview">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Users className="h-4 w-4 text-primary" />
              Generated shopper population ({generatedShoppers.length})
            </CardTitle>
            <CardDescription>
              Backend-generated profiles and saved assignments. AI profiles contain structured
              traits, not executable scripts.
            </CardDescription>
          </CardHeader>
          <CardContent className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-xs">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">Customer</th>
                  <th className="py-2 pr-3">Persona</th>
                  <th className="py-2 pr-3">Assigned channel</th>
                  <th className="py-2 pr-3">Objective</th>
                  <th className="py-2 pr-3">Loyalty points</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {generatedShoppers.map((shopper) => (
                  <tr key={shopper.id}>
                    <td className="py-2 pr-3 font-mono font-semibold">
                      {shopper.customer_id}
                    </td>
                    <td className="py-2 pr-3">
                      <Badge variant="outline">{shopper.persona_name}</Badge>
                    </td>
                    <td className="py-2 pr-3">{shopper.preferred_channel}</td>
                    <td className="max-w-sm py-2 pr-3 text-muted-foreground">
                      {shopper.shopping_objective}
                    </td>
                    <td className="py-2 pr-3 font-mono">{shopper.loyalty_points_balance}</td>
                    <td className="py-2">
                      <Badge variant={shopper.status === "ready" ? "success" : "outline"}>
                        {shopper.status}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardContent>
        </Card>
      ) : null}

      {hasGeneratedPopulation && isSaved ? (
        <Alert>
          <AlertTitle>Shopper configuration saved</AlertTitle>
          <AlertDescription>
            The saved population and supported run settings will be used when the simulation starts.
            <Button
              className="ml-2"
              variant="outline"
              size="sm"
              onClick={() =>
                navigate(
                  `/simulations/review${campaignId ? `?campaignId=${encodeURIComponent(campaignId)}` : ""}`
                )
              }
            >
              <Play className="h-3 w-3" />
              Review and launch
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}
    </div>
  );
}
