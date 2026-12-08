import {
  ArrowLeft,
  ArrowRight,
  Check,
  Circle,
  LoaderCircle,
  Save,
  Store,
} from "lucide-react";
import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { useAuth } from "@/app/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  completeOnboarding,
  getOnboardingState,
  saveOnboardingDraft,
  type IntegrationSetupStatus,
  type InventoryModel,
  type OnboardingConfiguration,
  type SalesChannel,
} from "@/services/onboardingService";

const STEPS = [
  { title: "Business profile", description: "Tell us about your business." },
  { title: "Sales channels", description: "Choose where you sell." },
  { title: "Inventory model", description: "Set how stock is shared." },
  { title: "Business systems", description: "Review connection requirements." },
  { title: "Review", description: "Confirm your configuration." },
];

const CHANNELS: { id: SalesChannel; label: string; description: string }[] = [
  { id: "ecommerce", label: "Ecommerce website", description: "Your direct online storefront" },
  { id: "physical_retail", label: "Physical retail stores", description: "In-person sales locations" },
  { id: "pos", label: "POS system", description: "Point-of-sale checkout" },
  { id: "mobile_app", label: "Mobile application", description: "Your branded shopping app" },
  { id: "marketplace", label: "Marketplace", description: "Third-party marketplace sales" },
];

const INVENTORY_MODELS: {
  id: InventoryModel;
  label: string;
  description: string;
}[] = [
  {
    id: "shared",
    label: "Shared inventory across channels",
    description: "Online and physical stores draw from the same available stock pool.",
  },
  {
    id: "separate",
    label: "Separate inventory per channel",
    description: "Each channel maintains its own stock allocation.",
  },
  {
    id: "warehouse",
    label: "Warehouse-based inventory",
    description: "Stock is assigned to warehouses and fulfillment locations.",
  },
  {
    id: "multiple_stores",
    label: "Multiple store inventory",
    description: "Stock is held and tracked independently at each store.",
  },
];

const EMPTY_CONFIGURATION: OnboardingConfiguration = {
  business_name: null,
  industry: null,
  country: null,
  currency: null,
  business_description: null,
  physical_store_count: 0,
  ecommerce_website_url: null,
  selected_channels: [],
  inventory_model: null,
};

type ConfigurationField = keyof OnboardingConfiguration;
type FieldErrors = Partial<Record<ConfigurationField, string>>;
type SaveAction = "draft" | "continue" | null;

function formConfiguration(
  configuration: OnboardingConfiguration,
  fallbackBusinessName: string
): OnboardingConfiguration {
  return {
    ...configuration,
    business_name: configuration.business_name ?? fallbackBusinessName,
    industry: configuration.industry ?? "",
    country: configuration.country ?? "",
    currency: configuration.currency ?? "",
    business_description: configuration.business_description ?? "",
    physical_store_count: configuration.physical_store_count ?? 0,
    ecommerce_website_url: configuration.ecommerce_website_url ?? "",
    selected_channels: configuration.selected_channels ?? [],
    inventory_model: configuration.inventory_model ?? null,
  };
}

function apiConfiguration(configuration: OnboardingConfiguration): OnboardingConfiguration {
  return {
    ...configuration,
    business_name: configuration.business_name?.trim() || null,
    industry: configuration.industry?.trim() || null,
    country: configuration.country?.trim().toUpperCase() || null,
    currency: configuration.currency?.trim().toUpperCase() || null,
    business_description: configuration.business_description?.trim() || null,
    ecommerce_website_url: configuration.ecommerce_website_url?.trim() || null,
  };
}

function validateWebsite(value: string | null): boolean {
  if (!value) return false;
  try {
    const url = new URL(value);
    return url.protocol === "https:" || url.protocol === "http:";
  } catch {
    return false;
  }
}

function validateStep(step: number, config: OnboardingConfiguration): FieldErrors {
  const errors: FieldErrors = {};
  if (step === 0 || step === 4) {
    if (!config.business_name?.trim()) errors.business_name = "Enter your business name.";
    if (!config.industry?.trim()) errors.industry = "Enter an industry or category.";
    if (!config.country?.trim()) errors.country = "Select your country.";
    if (!config.currency?.trim()) errors.currency = "Select your currency.";
    if (!config.business_description?.trim()) {
      errors.business_description = "Add a short business description.";
    }
    if (config.physical_store_count === null || config.physical_store_count < 0) {
      errors.physical_store_count = "Enter a valid number of physical stores.";
    }
  }
  if (step === 1 || step === 4) {
    if (config.selected_channels.length === 0) {
      errors.selected_channels = "Choose at least one sales channel.";
    }
    if (
      config.selected_channels.includes("ecommerce") &&
      !validateWebsite(config.ecommerce_website_url)
    ) {
      errors.ecommerce_website_url = "Enter a valid website URL for the ecommerce channel.";
    }
    if (
      config.selected_channels.includes("physical_retail") &&
      (config.physical_store_count ?? 0) < 1
    ) {
      errors.physical_store_count = "Enter at least one physical store.";
    }
  }
  if ((step === 2 || step === 4) && !config.inventory_model) {
    errors.inventory_model = "Choose an inventory model.";
  }
  return errors;
}

function fieldError(errors: FieldErrors, field: ConfigurationField) {
  const message = errors[field];
  return message ? <p className="mt-1 text-xs text-red-700">{message}</p> : null;
}

function getIntegrationBadge(status: IntegrationSetupStatus) {
  if (status.state === "connected" || status.state === "demo_connected") {
    return <Badge variant="success">{status.state === "demo_connected" ? "Demo connected" : "Connected"}</Badge>;
  }
  if (status.state === "requires_configuration") {
    return <Badge variant="warning">Requires configuration</Badge>;
  }
  return <Badge variant="outline">Not connected</Badge>;
}

function SummaryLine({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 border-b border-slate-100 py-3 last:border-0 sm:flex-row sm:items-start sm:justify-between">
      <dt className="text-sm text-slate-500">{label}</dt>
      <dd className="max-w-[65%] text-sm font-medium text-slate-900">{value}</dd>
    </div>
  );
}

export function RetailerOnboardingPage() {
  const { user, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [configuration, setConfiguration] = useState<OnboardingConfiguration>(() =>
    formConfiguration(EMPTY_CONFIGURATION, user?.company_name ?? "")
  );
  const [integrationSystems, setIntegrationSystems] = useState<IntegrationSetupStatus[]>([]);
  const [step, setStep] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadVersion, setLoadVersion] = useState(0);
  const [action, setAction] = useState<SaveAction>(null);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [requestError, setRequestError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (!user || user.is_demo || user.onboarding_completed) {
      setLoading(false);
      return () => {
        active = false;
      };
    }

    setLoading(true);
    setRequestError(null);
    getOnboardingState()
      .then((state) => {
        if (!active) return;
        setConfiguration(formConfiguration(state.configuration, user.company_name));
        setIntegrationSystems(state.integration_systems);
      })
      .catch((reason: unknown) => {
        if (active) {
          setRequestError(
            reason instanceof Error ? reason.message : "Unable to load saved onboarding progress."
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [user, loadVersion]);

  if (user?.is_demo || user?.onboarding_completed) {
    return <Navigate to="/" replace />;
  }

  function update<K extends ConfigurationField>(
    key: K,
    value: OnboardingConfiguration[K]
  ) {
    setConfiguration((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
    setRequestError(null);
    setSavedMessage(null);
  }

  async function saveDraft(): Promise<void> {
    setAction("draft");
    setRequestError(null);
    setSavedMessage(null);
    try {
      const state = await saveOnboardingDraft(apiConfiguration(configuration));
      setIntegrationSystems(state.integration_systems);
      setSavedMessage("Your progress has been saved as a draft.");
    } catch (reason) {
      setRequestError(reason instanceof Error ? reason.message : "Unable to save onboarding progress.");
    } finally {
      setAction(null);
    }
  }

  async function continueStep() {
    const stepErrors = validateStep(step, configuration);
    setErrors(stepErrors);
    if (Object.keys(stepErrors).length > 0) return;

    if (step < STEPS.length - 1) {
      setAction("continue");
      setRequestError(null);
      setSavedMessage(null);
      try {
        const state = await saveOnboardingDraft(apiConfiguration(configuration));
        setIntegrationSystems(state.integration_systems);
        setStep((current) => current + 1);
      } catch (reason) {
        setRequestError(reason instanceof Error ? reason.message : "Unable to save onboarding progress.");
      } finally {
        setAction(null);
      }
      return;
    }

    setAction("continue");
    setRequestError(null);
    setSavedMessage(null);
    try {
      const state = await completeOnboarding(apiConfiguration(configuration));
      const currentUser = await refreshUser();
      navigate("/", {
        replace: true,
        state: { welcomeMessage: `Welcome to ${state.retailer_name ?? currentUser.company_name}.` },
      });
    } catch (reason) {
      setRequestError(reason instanceof Error ? reason.message : "Unable to complete retailer onboarding.");
    } finally {
      setAction(null);
    }
  }

  const selectedChannelNames = CHANNELS
    .filter((channel) => configuration.selected_channels.includes(channel.id))
    .map((channel) => channel.label)
    .join(", ");
  const inventoryLabel =
    INVENTORY_MODELS.find((model) => model.id === configuration.inventory_model)?.label ?? "Not selected";

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600">
        <p role="status" className="flex items-center gap-2 text-sm">
          <LoaderCircle className="h-4 w-4 animate-spin" />
          Loading your saved retailer setup…
        </p>
      </main>
    );
  }

  if (requestError && integrationSystems.length === 0) {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center">
        <p role="alert" className="max-w-lg text-sm text-red-800">
          We couldn’t load retailer onboarding: {requestError}
        </p>
        <Button type="button" onClick={() => setLoadVersion((version) => version + 1)}>
          Try again
        </Button>
        <Link to="/login" className="text-sm font-medium text-slate-600 hover:text-slate-950">
          Sign out
        </Link>
      </main>
    );
  }

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-6 sm:px-8 sm:py-10">
      <div className="mx-auto max-w-5xl">
        <header className="mb-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-slate-900 text-emerald-300">
              <Store className="h-5 w-5" />
            </span>
            <div>
              <p className="text-sm font-bold text-slate-950">Business World Engine</p>
              <p className="text-xs text-slate-500">Retailer setup</p>
            </div>
          </div>
          <Link to="/" className="text-sm text-slate-500 hover:text-slate-900">
            Exit setup
          </Link>
        </header>

        <section className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
          <div className="border-b border-slate-200 px-5 py-6 sm:px-9">
            <div className="mb-6 flex items-end justify-between gap-4">
              <div>
                <p className="text-xs font-semibold uppercase tracking-[0.16em] text-emerald-800">
                  Retailer onboarding
                </p>
                <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-950">
                  Set up your business environment
                </h1>
              </div>
              <span className="hidden text-sm text-slate-500 sm:block">
                Step {step + 1} of {STEPS.length}
              </span>
            </div>

            <ol className="grid grid-cols-5 gap-2" aria-label="Onboarding progress">
              {STEPS.map((item, index) => {
                const isComplete = index < step;
                const isCurrent = index === step;
                return (
                  <li
                    key={item.title}
                    className={`min-w-0 border-t-2 pt-3 ${
                      isCurrent || isComplete ? "border-emerald-700" : "border-slate-200"
                    }`}
                    aria-current={isCurrent ? "step" : undefined}
                  >
                    <span className="flex items-center gap-1.5 text-xs font-medium text-slate-700 sm:text-sm">
                      {isComplete ? (
                        <Check className="h-4 w-4 shrink-0 text-emerald-700" />
                      ) : isCurrent ? (
                        <span className="h-2 w-2 shrink-0 rounded-full bg-emerald-700" />
                      ) : (
                        <Circle className="h-3.5 w-3.5 shrink-0 text-slate-300" />
                      )}
                      <span className="truncate">{item.title}</span>
                    </span>
                  </li>
                );
              })}
            </ol>
          </div>

          <div className="min-h-[410px] px-5 py-7 sm:px-9 sm:py-9">
            <div className="mb-6">
              <h2 className="text-xl font-semibold text-slate-950">{STEPS[step].title}</h2>
              <p className="mt-1 text-sm text-slate-500">{STEPS[step].description}</p>
            </div>

            {requestError ? (
              <div role="alert" className="mb-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                {requestError}
              </div>
            ) : null}
            {savedMessage ? (
              <div role="status" className="mb-5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
                {savedMessage}
              </div>
            ) : null}

            {step === 0 ? (
              <div className="grid gap-x-6 gap-y-5 md:grid-cols-2">
                <div>
                  <label htmlFor="business_name" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Business name
                  </label>
                  <Input
                    id="business_name"
                    value={configuration.business_name ?? ""}
                    onChange={(event) => update("business_name", event.target.value)}
                    autoComplete="organization"
                    maxLength={255}
                    aria-invalid={Boolean(errors.business_name)}
                  />
                  {fieldError(errors, "business_name")}
                </div>
                <div>
                  <label htmlFor="industry" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Industry / category
                  </label>
                  <Input
                    id="industry"
                    value={configuration.industry ?? ""}
                    onChange={(event) => update("industry", event.target.value)}
                    placeholder="e.g. Fashion Retail"
                    maxLength={120}
                    aria-invalid={Boolean(errors.industry)}
                  />
                  {fieldError(errors, "industry")}
                </div>
                <div>
                  <label htmlFor="country" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Country
                  </label>
                  <select
                    id="country"
                    value={configuration.country ?? ""}
                    onChange={(event) => update("country", event.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700"
                    aria-invalid={Boolean(errors.country)}
                  >
                    <option value="">Select a country</option>
                    <option value="IN">India</option>
                    <option value="US">United States</option>
                    <option value="GB">United Kingdom</option>
                    <option value="CA">Canada</option>
                    <option value="AU">Australia</option>
                    <option value="SG">Singapore</option>
                  </select>
                  {fieldError(errors, "country")}
                </div>
                <div>
                  <label htmlFor="currency" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Currency
                  </label>
                  <select
                    id="currency"
                    value={configuration.currency ?? ""}
                    onChange={(event) => update("currency", event.target.value)}
                    className="flex h-9 w-full rounded-md border border-input bg-background px-3 py-1 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700"
                    aria-invalid={Boolean(errors.currency)}
                  >
                    <option value="">Select a currency</option>
                    <option value="INR">INR (₹)</option>
                    <option value="USD">USD ($)</option>
                    <option value="GBP">GBP (£)</option>
                    <option value="EUR">EUR (€)</option>
                    <option value="CAD">CAD ($)</option>
                    <option value="AUD">AUD ($)</option>
                    <option value="SGD">SGD ($)</option>
                  </select>
                  {fieldError(errors, "currency")}
                </div>
                <div>
                  <label htmlFor="physical_store_count" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Number of physical stores
                  </label>
                  <Input
                    id="physical_store_count"
                    type="number"
                    min={0}
                    max={500}
                    value={configuration.physical_store_count ?? 0}
                    onChange={(event) => update("physical_store_count", Number(event.target.value))}
                    aria-invalid={Boolean(errors.physical_store_count)}
                  />
                  <p className="mt-1 text-xs text-slate-500">Enter 0 if you do not operate physical stores.</p>
                  {fieldError(errors, "physical_store_count")}
                </div>
                <div>
                  <label htmlFor="ecommerce_website_url" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Ecommerce website URL
                  </label>
                  <Input
                    id="ecommerce_website_url"
                    type="url"
                    value={configuration.ecommerce_website_url ?? ""}
                    onChange={(event) => update("ecommerce_website_url", event.target.value)}
                    placeholder="https://yourstore.example"
                    maxLength={500}
                    aria-invalid={Boolean(errors.ecommerce_website_url)}
                  />
                  <p className="mt-1 text-xs text-slate-500">Required when you select an ecommerce channel.</p>
                  {fieldError(errors, "ecommerce_website_url")}
                </div>
                <div className="md:col-span-2">
                  <label htmlFor="business_description" className="mb-1.5 block text-sm font-medium text-slate-700">
                    Business description
                  </label>
                  <textarea
                    id="business_description"
                    value={configuration.business_description ?? ""}
                    onChange={(event) => update("business_description", event.target.value)}
                    maxLength={1000}
                    rows={3}
                    className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-700"
                    placeholder="Briefly describe your business and operating model."
                    aria-invalid={Boolean(errors.business_description)}
                  />
                  <p className="mt-1 text-xs text-slate-500">
                    {(configuration.business_description ?? "").length}/1000 characters
                  </p>
                  {fieldError(errors, "business_description")}
                </div>
              </div>
            ) : null}

            {step === 1 ? (
              <div className="space-y-3">
                {CHANNELS.map((channel) => {
                  const checked = configuration.selected_channels.includes(channel.id);
                  return (
                    <label
                      key={channel.id}
                      className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors ${
                        checked ? "border-emerald-700 bg-emerald-50/60" : "border-slate-200 hover:bg-slate-50"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(event) => {
                          const next = event.target.checked
                            ? [...configuration.selected_channels, channel.id]
                            : configuration.selected_channels.filter((item) => item !== channel.id);
                          update("selected_channels", next);
                        }}
                        className="mt-0.5 h-4 w-4 rounded border-slate-300 accent-emerald-700"
                      />
                      <span>
                        <span className="block text-sm font-medium text-slate-900">{channel.label}</span>
                        <span className="mt-0.5 block text-xs text-slate-500">{channel.description}</span>
                      </span>
                    </label>
                  );
                })}
                {fieldError(errors, "selected_channels")}
                {configuration.selected_channels.includes("ecommerce") ? (
                  <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-3 text-sm text-blue-900">
                    Ecommerce website: {configuration.ecommerce_website_url || "Add a website in Business profile."}
                    {fieldError(errors, "ecommerce_website_url")}
                  </div>
                ) : null}
              </div>
            ) : null}

            {step === 2 ? (
              <div className="space-y-3">
                {INVENTORY_MODELS.map((model) => (
                  <label
                    key={model.id}
                    className={`flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors ${
                      configuration.inventory_model === model.id
                        ? "border-emerald-700 bg-emerald-50/60"
                        : "border-slate-200 hover:bg-slate-50"
                    }`}
                  >
                    <input
                      type="radio"
                      name="inventory_model"
                      value={model.id}
                      checked={configuration.inventory_model === model.id}
                      onChange={() => update("inventory_model", model.id)}
                      className="mt-0.5 h-4 w-4 accent-emerald-700"
                    />
                    <span>
                      <span className="block text-sm font-medium text-slate-900">{model.label}</span>
                      <span className="mt-0.5 block text-xs leading-5 text-slate-500">{model.description}</span>
                    </span>
                  </label>
                ))}
                {fieldError(errors, "inventory_model")}
              </div>
            ) : null}

            {step === 3 ? (
              <div className="space-y-3">
                <p className="mb-4 text-sm leading-6 text-slate-600">
                  These are setup states only. No external account has been connected or tested.
                </p>
                {integrationSystems.map((system) => (
                  <div
                    key={system.key}
                    className="flex flex-col gap-2 rounded-xl border border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div>
                      <p className="text-sm font-medium text-slate-900">{system.label}</p>
                      <p className="mt-1 text-xs text-slate-500">{system.detail}</p>
                    </div>
                    {getIntegrationBadge(system)}
                  </div>
                ))}
              </div>
            ) : null}

            {step === 4 ? (
              <div className="space-y-7">
                <section>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">Business profile</h3>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setStep(0)}>Edit</Button>
                  </div>
                  <dl className="rounded-xl border border-slate-200 px-4">
                    <SummaryLine label="Business" value={configuration.business_name || "—"} />
                    <SummaryLine label="Industry" value={configuration.industry || "—"} />
                    <SummaryLine label="Country" value={configuration.country || "—"} />
                    <SummaryLine label="Currency" value={configuration.currency || "—"} />
                    <SummaryLine label="Physical stores" value={String(configuration.physical_store_count ?? 0)} />
                    <SummaryLine label="Ecommerce website" value={configuration.ecommerce_website_url || "Not provided"} />
                    <SummaryLine label="Description" value={configuration.business_description || "—"} />
                  </dl>
                </section>

                <section>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">Sales channels</h3>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setStep(1)}>Edit</Button>
                  </div>
                  <div className="rounded-xl border border-slate-200 px-4">
                    <SummaryLine label="Selected" value={selectedChannelNames || "None"} />
                    <SummaryLine
                      label="Physical stores"
                      value={configuration.selected_channels.includes("physical_retail")
                        ? String(configuration.physical_store_count ?? 0)
                        : "Not selected"}
                    />
                  </div>
                </section>

                <section>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">Inventory model</h3>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setStep(2)}>Edit</Button>
                  </div>
                  <div className="rounded-xl border border-slate-200 px-4">
                    <SummaryLine label="Model" value={inventoryLabel} />
                  </div>
                </section>

                <section>
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-slate-900">Business systems</h3>
                    <Button type="button" variant="ghost" size="sm" onClick={() => setStep(3)}>Edit</Button>
                  </div>
                  <div className="divide-y divide-slate-100 rounded-xl border border-slate-200 px-4">
                    {integrationSystems.map((system) => (
                      <div key={system.key} className="flex items-center justify-between gap-3 py-3">
                        <span className="text-sm text-slate-700">{system.label}</span>
                        {getIntegrationBadge(system)}
                      </div>
                    ))}
                  </div>
                </section>
              </div>
            ) : null}

            {Object.keys(errors).length > 0 && step === 4 ? (
              <div role="alert" className="mt-5 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                Review the marked fields before completing setup.
              </div>
            ) : null}
          </div>

          <footer className="flex flex-col-reverse gap-3 border-t border-slate-200 bg-slate-50/70 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-9">
            <Button
              type="button"
              variant="outline"
              disabled={step === 0 || action !== null}
              onClick={() => {
                setErrors({});
                setRequestError(null);
                setSavedMessage(null);
                setStep((current) => Math.max(0, current - 1));
              }}
            >
              <ArrowLeft className="h-4 w-4" />
              Back
            </Button>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Button
                type="button"
                variant="outline"
                disabled={action !== null}
                onClick={saveDraft}
              >
                {action === "draft" ? (
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                ) : (
                  <Save className="h-4 w-4" />
                )}
                Save as Draft
              </Button>
              <Button
                type="button"
                disabled={action !== null}
                onClick={continueStep}
                className="bg-emerald-700 text-white hover:bg-emerald-800"
              >
                {action === "continue" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : null}
                {step === STEPS.length - 1 ? "Save and Continue" : "Continue"}
                {step < STEPS.length - 1 && action !== "continue" ? <ArrowRight className="h-4 w-4" /> : null}
              </Button>
            </div>
          </footer>
        </section>
        <p className="mt-4 text-center text-xs text-slate-500">
          Your progress is saved to your authenticated workspace. You can return to previous steps without losing it.
        </p>
      </div>
    </main>
  );
}
