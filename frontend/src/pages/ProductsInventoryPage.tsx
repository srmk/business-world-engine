import {
  AlertTriangle,
  Archive,
  ArrowDown,
  ArrowUp,
  Boxes,
  CircleDollarSign,
  Download,
  FileUp,
  History,
  Package,
  Plus,
  RefreshCw,
  Search,
  ShoppingBag,
  Store,
  X,
} from "lucide-react";
import {
  Children,
  cloneElement,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
  type ReactElement,
  type ReactNode,
} from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { useAuth } from "@/app/AuthProvider";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import {
  archiveManagedProduct,
  createManagedProduct,
  downloadManagedProductsCsv,
  fetchManagedProducts,
  fetchProductActivity,
  importManagedProducts,
  restoreManagedProduct,
  updateManagedProduct,
} from "@/services/catalogService";
import { ApiError } from "@/services/apiClient";
import type { ManagedProduct, ProductUpsertPayload } from "@/types/api";

const PAGE_SIZE = 10;

interface ProductFormValues {
  sku: string;
  name: string;
  category: string;
  description: string;
  cost_price: string;
  selling_price: string;
  available_stock: string;
  safety_buffer: string;
  minimum_margin_percent: string;
  normal_price_min: string;
  normal_price_max: string;
  online_enabled: boolean;
  physical_store_enabled: boolean;
}

const emptyForm: ProductFormValues = {
  sku: "",
  name: "",
  category: "",
  description: "",
  cost_price: "",
  selling_price: "",
  available_stock: "0",
  safety_buffer: "0",
  minimum_margin_percent: "0",
  normal_price_min: "",
  normal_price_max: "",
  online_enabled: true,
  physical_store_enabled: true,
};

function formFromProduct(product: ManagedProduct): ProductFormValues {
  return {
    sku: product.sku,
    name: product.name,
    category: product.category,
    description: product.description,
    cost_price: product.cost_price,
    selling_price: product.selling_price,
    available_stock: String(product.available_stock),
    safety_buffer: String(product.safety_buffer),
    minimum_margin_percent: product.minimum_margin_percent,
    normal_price_min: product.normal_price_min,
    normal_price_max: product.normal_price_max,
    online_enabled: product.online_enabled,
    physical_store_enabled: product.physical_store_enabled,
  };
}

function productPayload(values: ProductFormValues): ProductUpsertPayload {
  return {
    ...values,
    available_stock: Number(values.available_stock),
    safety_buffer: Number(values.safety_buffer),
  };
}

function money(value: string, currency: string): string {
  const amount = Number(value);
  if (!Number.isFinite(amount)) return `${currency} ${value}`;
  try {
    return new Intl.NumberFormat("en-IN", {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${currency} ${value}`;
  }
}

function dateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short" }).format(date);
}

function productStatusBadge(product: ManagedProduct): { label: string; tone: string } {
  if (!product.is_active) return { label: "Archived", tone: "outline" };
  if (product.available_stock === 0) return { label: "Out of stock", tone: "destructive" };
  if (product.available_stock <= product.safety_buffer) {
    return { label: "Low stock", tone: "warning" };
  }
  return { label: "In stock", tone: "success" };
}

function ProductForm({
  product,
  initialValues,
  pending,
  error,
  onClose,
  onSubmit,
}: {
  product: ManagedProduct | null;
  initialValues: ProductFormValues;
  pending: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (payload: ProductUpsertPayload) => void;
}) {
  const [values, setValues] = useState(initialValues);
  const [validationMessage, setValidationMessage] = useState<string | null>(null);

  function update<K extends keyof ProductFormValues>(key: K, value: ProductFormValues[K]) {
    setValues((current) => ({ ...current, [key]: value }));
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const stock = Number(values.available_stock);
    const safety = Number(values.safety_buffer);
    if (!Number.isInteger(stock) || stock < 0 || !Number.isInteger(safety) || safety < 0) {
      setValidationMessage("Stock and low-stock threshold must be whole numbers of zero or more.");
      return;
    }
    if (
      !values.sku.trim() ||
      !values.name.trim() ||
      !values.category.trim() ||
      !values.cost_price ||
      !values.selling_price ||
      !values.normal_price_min ||
      !values.normal_price_max
    ) {
      setValidationMessage("Complete all required product and pricing fields.");
      return;
    }
    setValidationMessage(null);
    onSubmit(productPayload(values));
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/30" role="presentation">
      <button
        className="absolute inset-0 cursor-default"
        aria-label="Close product form"
        onClick={onClose}
      />
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="product-form-title"
        className="relative flex h-full w-full max-w-xl flex-col overflow-y-auto bg-background shadow-xl"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between border-b bg-background px-6 py-5">
          <div>
            <h2 id="product-form-title" className="text-lg font-semibold">
              {product ? "Edit product" : "Add product"}
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">
              Product prices and stock are saved to this retailer's catalog.
            </p>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form className="flex-1 space-y-6 p-6" onSubmit={submit}>
          {validationMessage || error ? (
            <Alert variant="destructive">
              <AlertTitle>Product could not be saved</AlertTitle>
              <AlertDescription>{validationMessage ?? error}</AlertDescription>
            </Alert>
          ) : null}

          <section className="space-y-4">
            <h3 className="text-sm font-semibold">Product details</h3>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Product name" required>
                <Input
                  required
                  maxLength={255}
                  value={values.name}
                  onChange={(event) => update("name", event.target.value)}
                />
              </Field>
              <Field label="SKU" required>
                <Input
                  required
                  maxLength={64}
                  pattern="[A-Za-z0-9._-]+"
                  value={values.sku}
                  onChange={(event) => update("sku", event.target.value)}
                />
              </Field>
              <Field label="Category" required>
                <Input
                  required
                  maxLength={120}
                  value={values.category}
                  onChange={(event) => update("category", event.target.value)}
                />
              </Field>
              <Field label="Product cost" required>
                <Input
                  required
                  type="number"
                  min="0"
                  step="0.01"
                  value={values.cost_price}
                  onChange={(event) => update("cost_price", event.target.value)}
                />
              </Field>
              <Field label="Selling price" required>
                <Input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={values.selling_price}
                  onChange={(event) => update("selling_price", event.target.value)}
                />
              </Field>
              <Field label="Minimum permitted margin (%)" required>
                <Input
                  required
                  type="number"
                  min="0"
                  max="10000"
                  step="0.01"
                  value={values.minimum_margin_percent}
                  onChange={(event) => update("minimum_margin_percent", event.target.value)}
                />
              </Field>
              <Field label="Normal price range — minimum" required>
                <Input
                  required
                  type="number"
                  min="0"
                  step="0.01"
                  value={values.normal_price_min}
                  onChange={(event) => update("normal_price_min", event.target.value)}
                />
              </Field>
              <Field label="Normal price range — maximum" required>
                <Input
                  required
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={values.normal_price_max}
                  onChange={(event) => update("normal_price_max", event.target.value)}
                />
              </Field>
            </div>
            <Field label="Description">
              <textarea
                maxLength={4000}
                rows={3}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                value={values.description}
                onChange={(event) => update("description", event.target.value)}
              />
            </Field>
          </section>

          <section className="space-y-4 border-t pt-5">
            <h3 className="text-sm font-semibold">Shared inventory</h3>
            <p className="text-xs text-muted-foreground">
              Online and store visibility use the same available pool; channel quantities are not
              separate allocations.
            </p>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Available stock" required>
                <Input
                  required
                  type="number"
                  min="0"
                  step="1"
                  value={values.available_stock}
                  onChange={(event) => update("available_stock", event.target.value)}
                />
              </Field>
              <Field label="Low-stock threshold">
                <Input
                  type="number"
                  min="0"
                  step="1"
                  value={values.safety_buffer}
                  onChange={(event) => update("safety_buffer", event.target.value)}
                />
              </Field>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              <ChannelToggle
                label="Ecommerce website"
                checked={values.online_enabled}
                onChange={(checked) => update("online_enabled", checked)}
              />
              <ChannelToggle
                label="Physical store"
                checked={values.physical_store_enabled}
                onChange={(checked) => update("physical_store_enabled", checked)}
              />
            </div>
          </section>

          <div className="flex justify-end gap-2 border-t pt-5">
            <Button type="button" variant="outline" onClick={onClose} disabled={pending}>
              Cancel
            </Button>
            <Button type="submit" disabled={pending}>
              {pending ? "Saving…" : product ? "Save changes" : "Create product"}
            </Button>
          </div>
        </form>
      </section>
    </div>
  );
}

function Field({
  label,
  required = false,
  children,
}: {
  label: string;
  required?: boolean;
  children: ReactElement<{ id?: string }>;
}) {
  const id = `field-${label.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        {label}
        {required ? <span className="text-destructive"> *</span> : null}
      </Label>
      {cloneElement(children, { id })}
    </div>
  );
}

function ChannelToggle({
  label,
  checked,
  onChange,
}: {
  label: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
}) {
  return (
    <label className="flex items-center gap-2 rounded-md border px-3 py-2.5 text-sm">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="h-4 w-4 accent-emerald-700"
      />
      {label} availability
    </label>
  );
}

function ProductActivityPanel({
  product,
  currency,
  onClose,
}: {
  product: ManagedProduct;
  currency: string;
  onClose: () => void;
}) {
  const activityQuery = useQuery({
    queryKey: ["product-management", product.id, "activity"],
    queryFn: () => fetchProductActivity(product.id),
  });
  const activity = activityQuery.data;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-950/30" role="presentation">
      <button
        className="absolute inset-0 cursor-default"
        aria-label="Close product details"
        onClick={onClose}
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="product-details-title"
        className="relative h-full w-full max-w-xl overflow-y-auto bg-background shadow-xl"
      >
        <div className="sticky top-0 z-10 flex items-start justify-between border-b bg-background px-6 py-5">
          <div>
            <h2 id="product-details-title" className="text-lg font-semibold">
              Product details
            </h2>
            <p className="mt-1 text-sm text-muted-foreground">{product.sku}</p>
          </div>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Close">
            <X className="h-4 w-4" />
          </Button>
        </div>
        <div className="space-y-5 p-6">
          <Card>
            <CardContent className="flex gap-4 p-4">
              <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                <Package className="h-6 w-6" aria-label="Product image unavailable" />
              </div>
              <div className="min-w-0">
                <h3 className="font-semibold">{product.name}</h3>
                <p className="text-sm text-muted-foreground">
                  {product.category} · {product.sku}
                </p>
                <p className="mt-2 text-sm">{product.description || "No description provided."}</p>
              </div>
            </CardContent>
          </Card>

          <section className="rounded-lg border p-4">
            <h3 className="mb-3 text-sm font-semibold">Pricing and shared stock</h3>
            <dl className="grid grid-cols-2 gap-3 text-sm">
              <SummaryValue label="Product cost" value={money(product.cost_price, currency)} />
              <SummaryValue label="Selling price" value={money(product.selling_price, currency)} />
              <SummaryValue
                label="Normal price range"
                value={`${money(product.normal_price_min, currency)} – ${money(product.normal_price_max, currency)}`}
              />
              <SummaryValue
                label="Minimum margin"
                value={`${product.minimum_margin_percent}%`}
              />
              <SummaryValue label="Available" value={String(product.available_stock)} />
              <SummaryValue label="Reserved" value={String(product.reserved_quantity)} />
              <SummaryValue label="Online view" value={product.online_enabled ? `${product.available_stock} shared` : "Disabled"} />
              <SummaryValue label="Store view" value={product.physical_store_enabled ? `${product.available_stock} shared` : "Disabled"} />
            </dl>
            <p className="mt-3 text-xs text-muted-foreground">
              Both channels draw from one pool. Displayed availability is not additive.
            </p>
          </section>

          {activityQuery.isLoading ? (
            <LoadingState label="Loading product activity" />
          ) : activityQuery.error ? (
            <ErrorState
              title="Unable to load product activity"
              message={
                activityQuery.error instanceof Error
                  ? activityQuery.error.message
                  : "Activity could not be loaded."
              }
              correlationId={
                activityQuery.error instanceof ApiError
                  ? activityQuery.error.correlationId
                  : null
              }
              onRetry={() => void activityQuery.refetch()}
            />
          ) : activity ? (
            <>
              <ActivityList
                title="Stock history"
                icon={<History className="h-4 w-4" />}
                empty="No stock movements have been recorded for this product yet."
              >
                {activity.movements.map((movement) => (
                  <ActivityRow
                    key={movement.id}
                    title={`${movement.movement_type.replaceAll("_", " ")} (${movement.quantity_delta >= 0 ? "+" : ""}${movement.quantity_delta})`}
                    description={`${movement.quantity_before} → ${movement.quantity_after} · ${movement.source.replaceAll("_", " ")}`}
                    date={dateTime(movement.created_at)}
                  />
                ))}
              </ActivityList>
              <ActivityList
                title="Recent reservations"
                icon={<Boxes className="h-4 w-4" />}
                empty={
                  activity.reservation_history_available
                    ? "No reservation records for this product."
                    : `Reservation history is not persisted yet. Current reserved quantity: ${activity.current_reserved_quantity}.`
                }
              >
                {activity.recent_reservations.map((reservation, index) => (
                  <ActivityRow
                    key={`${reservation.created_at}-${index}`}
                    title={`${reservation.quantity} units · ${reservation.channel_type}`}
                    description={reservation.status}
                    date={dateTime(reservation.created_at)}
                  />
                ))}
              </ActivityList>
              <ActivityList
                title="Recent sales"
                icon={<ShoppingBag className="h-4 w-4" />}
                empty="No simulated sales have been recorded for this product."
              >
                {activity.recent_sales.map((sale) => (
                  <ActivityRow
                    key={`${sale.order_id}-${sale.quantity}`}
                    title={`${sale.order_number} · ${sale.quantity} units`}
                    description={`${sale.channel_type.replaceAll("_", " ")} · ${sale.status} · ${money(sale.unit_paid_price, currency)}`}
                    date={dateTime(sale.created_at)}
                  />
                ))}
              </ActivityList>
            </>
          ) : null}
        </div>
      </aside>
    </div>
  );
}

function SummaryValue({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 font-medium">{value}</dd>
    </div>
  );
}

function ActivityList({
  title,
  icon,
  empty,
  children,
}: {
  title: string;
  icon: ReactNode;
  empty: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-lg border p-4">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
        <span className="text-muted-foreground">{icon}</span>
        {title}
      </h3>
      {Children.count(children) > 0 ? (
        <div className="divide-y">{children}</div>
      ) : (
        <p className="text-sm text-muted-foreground">{empty}</p>
      )}
    </section>
  );
}

function ActivityRow({
  title,
  description,
  date,
}: {
  title: string;
  description: string;
  date: string;
}) {
  return (
    <div className="flex items-start justify-between gap-3 py-2 first:pt-0 last:pb-0">
      <div>
        <p className="text-sm font-medium capitalize">{title}</p>
        <p className="text-xs text-muted-foreground">{description}</p>
      </div>
      <time className="shrink-0 text-right text-xs text-muted-foreground">{date}</time>
    </div>
  );
}

export function ProductsInventoryPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [stockStatus, setStockStatus] = useState("all");
  const [productStatus, setProductStatus] = useState("all");
  const [sortBy, setSortBy] = useState("name");
  const [sortOrder, setSortOrder] = useState("asc");
  const [page, setPage] = useState(1);
  const [drawer, setDrawer] = useState<"new" | ManagedProduct | null>(null);
  const [details, setDetails] = useState<ManagedProduct | null>(null);
  const [archiveConfirmation, setArchiveConfirmation] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const productsQuery = useQuery({
    queryKey: [
      "product-management",
      search,
      category,
      stockStatus,
      productStatus,
      sortBy,
      sortOrder,
      page,
    ],
    queryFn: () =>
      fetchManagedProducts({
        search,
        category,
        stockStatus,
        productStatus,
        sortBy,
        sortOrder,
        page,
        pageSize: PAGE_SIZE,
      }),
  });

  const invalidateCatalog = () => {
    void queryClient.invalidateQueries({ queryKey: ["product-management"] });
    void queryClient.invalidateQueries({ queryKey: ["catalog", "products"] });
    void queryClient.invalidateQueries({ queryKey: ["catalog", "inventory"] });
  };

  const saveMutation = useMutation({
    mutationFn: ({ product, payload }: { product: ManagedProduct | null; payload: ProductUpsertPayload }) =>
      product
        ? updateManagedProduct(product.id, payload)
        : createManagedProduct(payload),
    onSuccess: (_saved, variables) => {
      setDrawer(null);
      setMutationError(null);
      setNotice(variables.product ? "Product changes saved." : "Product added to the catalog.");
      invalidateCatalog();
    },
    onError: (error) => setMutationError(error instanceof Error ? error.message : "Product could not be saved."),
  });

  const archiveMutation = useMutation({
    mutationFn: archiveManagedProduct,
    onSuccess: () => {
      setArchiveConfirmation(null);
      setNotice("Product archived. Existing order and simulation history is retained.");
      invalidateCatalog();
    },
    onError: (error) => setMutationError(error instanceof Error ? error.message : "Product could not be archived."),
  });

  const restoreMutation = useMutation({
    mutationFn: restoreManagedProduct,
    onSuccess: () => {
      setNotice("Product restored to the active catalog.");
      invalidateCatalog();
    },
    onError: (error) => setMutationError(error instanceof Error ? error.message : "Product could not be restored."),
  });

  const importMutation = useMutation({
    mutationFn: importManagedProducts,
    onSuccess: (result) => {
      setNotice(`CSV import complete: ${result.created_count} created, ${result.updated_count} updated.`);
      setMutationError(null);
      invalidateCatalog();
    },
    onError: (error) => setMutationError(error instanceof Error ? error.message : "CSV import failed."),
  });

  useEffect(() => {
    setPage(1);
  }, [search, category, stockStatus, productStatus, sortBy, sortOrder]);

  const data = productsQuery.data;
  const error = productsQuery.error;
  const sharedInventorySupported = data?.shared_inventory_enabled ?? true;
  const isDemo = Boolean(user?.is_demo);
  const refresh = () => void productsQuery.refetch();

  async function handleExport() {
    setMutationError(null);
    try {
      const blob = await downloadManagedProductsCsv();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "products.csv";
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (exportError) {
      setMutationError(
        exportError instanceof Error ? exportError.message : "Products could not be exported."
      );
    }
  }

  async function handleImport(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setMutationError("Choose a .csv file to import.");
      return;
    }
    try {
      const csv = await file.text();
      importMutation.mutate(csv);
    } catch {
      setMutationError("The selected CSV file could not be read.");
    }
  }

  function setSort(field: string) {
    if (sortBy === field) setSortOrder((current) => (current === "asc" ? "desc" : "asc"));
    else {
      setSortBy(field);
      setSortOrder("asc");
    }
  }

  function openNewProduct() {
    setMutationError(null);
    setDrawer("new");
  }

  function submitProduct(payload: ProductUpsertPayload) {
    saveMutation.mutate({
      product: drawer && drawer !== "new" ? drawer : null,
      payload,
    });
  }

  if (productsQuery.isLoading) {
    return <LoadingState label="Loading products and inventory" />;
  }
  if (error && !data) {
    return (
      <ErrorState
        title="Unable to load products and inventory"
        message={error instanceof Error ? error.message : "Retail catalog could not be loaded."}
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={refresh}
      />
    );
  }
  if (!data) return null;

  const summaryCards = [
    { title: "Total products", value: data.summary.total_products.toLocaleString(), icon: Package },
    { title: "Total stock units", value: data.summary.total_stock_units.toLocaleString(), icon: Boxes },
    { title: "Low stock products", value: data.summary.low_stock_products.toLocaleString(), icon: AlertTriangle },
    { title: "Out of stock", value: data.summary.out_of_stock_products.toLocaleString(), icon: Store },
    { title: "Inventory value at cost", value: money(data.summary.inventory_value, data.currency), icon: CircleDollarSign },
  ];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">Products &amp; Inventory</h1>
            {isDemo ? <Badge variant="outline">Demo environment</Badge> : null}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Manage product costs, selling prices, and inventory across your sales channels.
          </p>
          <p className="mt-1 text-sm font-medium">{data.retailer_name}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={fileInputRef}
            className="sr-only"
            type="file"
            accept=".csv,text/csv"
            aria-label="Import products CSV"
            onChange={(event) => void handleImport(event)}
          />
          <Button
            variant="outline"
            size="sm"
            onClick={() => fileInputRef.current?.click()}
            disabled={importMutation.isPending || !sharedInventorySupported}
          >
            <FileUp className="h-4 w-4" />
            {importMutation.isPending ? "Importing…" : "Import CSV"}
          </Button>
          <Button variant="outline" size="sm" onClick={() => void handleExport()}>
            <Download className="h-4 w-4" />
            Export products
          </Button>
          <Button size="sm" onClick={openNewProduct} disabled={!sharedInventorySupported}>
            <Plus className="h-4 w-4" />
            Add product
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={refresh}
            disabled={productsQuery.isFetching}
            aria-label="Refresh products"
          >
            <RefreshCw className="h-4 w-4" />
          </Button>
        </div>
      </header>

      {!sharedInventorySupported ? (
        <Alert variant="warning">
          <AlertTitle>Inventory model requires configuration</AlertTitle>
          <AlertDescription>
            Product stock editing currently supports shared inventory only. This retailer is
            configured for separate or warehouse-based stock, so import and edit actions are
            unavailable rather than writing misleading channel quantities.
          </AlertDescription>
        </Alert>
      ) : null}

      {mutationError ? (
        <Alert variant="destructive">
          <AlertTitle>Action could not be completed</AlertTitle>
          <AlertDescription>{mutationError}</AlertDescription>
        </Alert>
      ) : null}
      {notice ? (
        <Alert>
          <AlertDescription className="flex items-center justify-between gap-3">
            <span>{notice}</span>
            <Button variant="ghost" size="sm" onClick={() => setNotice(null)} aria-label="Dismiss notification">
              <X className="h-4 w-4" />
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5" aria-label="Inventory summary">
        {summaryCards.map((card) => {
          const Icon = card.icon;
          return (
            <Card key={card.title}>
              <CardContent className="flex items-start justify-between gap-3 p-4">
                <div>
                  <p className="text-xs font-medium text-muted-foreground">{card.title}</p>
                  <p className="mt-2 text-xl font-semibold">{card.value}</p>
                  {card.title === "Inventory value at cost" ? (
                    <p className="mt-1 text-xs text-muted-foreground">Current on-hand units × product cost</p>
                  ) : null}
                </div>
                <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
              </CardContent>
            </Card>
          );
        })}
      </section>

      {data.shared_inventory_enabled ? (
        <Alert>
          <AlertTitle>Shared inventory pool</AlertTitle>
          <AlertDescription>
            Ecommerce and physical store availability both draw from the same pool. Channel
            quantities shown below are visibility values, not separate stock allocations; a final
            unit cannot be independently sold twice.
          </AlertDescription>
        </Alert>
      ) : null}

      <Card>
        <CardHeader className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Product catalog</CardTitle>
              <p className="mt-1 text-sm text-muted-foreground">
                {data.total_items} products · prices in {data.currency}
              </p>
            </div>
            <div className="relative w-full sm:max-w-xs">
              <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                className="pl-9"
                placeholder="Search name or SKU"
                aria-label="Search products"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </div>
          </div>
          <div className="grid gap-2 sm:grid-cols-3">
            <Select aria-label="Filter by category" value={category} onChange={(event) => setCategory(event.target.value)}>
              <option value="">All categories</option>
              {data.categories.map((item) => <option value={item} key={item}>{item}</option>)}
            </Select>
            <Select aria-label="Filter by stock status" value={stockStatus} onChange={(event) => setStockStatus(event.target.value)}>
              <option value="all">All stock statuses</option>
              <option value="in_stock">In stock</option>
              <option value="low_stock">Low stock</option>
              <option value="out_of_stock">Out of stock</option>
            </Select>
            <Select aria-label="Filter by product status" value={productStatus} onChange={(event) => setProductStatus(event.target.value)}>
              <option value="all">All product statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Archived</option>
            </Select>
          </div>
        </CardHeader>
        <CardContent className="pt-0">
          {data.items.length === 0 ? (
            <EmptyState
              title="No products match these filters"
              description="Try another search or filter, or add a product to the retailer catalog."
              action={
                sharedInventorySupported ? (
                  <Button size="sm" onClick={openNewProduct}>
                    <Plus className="h-4 w-4" />
                    Add product
                  </Button>
                ) : null
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[1080px] text-left text-sm">
                <thead className="border-b text-xs text-muted-foreground">
                  <tr>
                    <SortableHeader label="Product" field="name" current={sortBy} order={sortOrder} onSort={setSort} />
                    <th scope="col" className="py-3 pr-3 font-medium">SKU</th>
                    <th scope="col" className="py-3 pr-3 font-medium">Category</th>
                    <th scope="col" className="py-3 pr-3 font-medium">Cost</th>
                    <SortableHeader label="Selling price" field="price" current={sortBy} order={sortOrder} onSort={setSort} />
                    <SortableHeader label="Available" field="stock" current={sortBy} order={sortOrder} onSort={setSort} />
                    <th scope="col" className="py-3 pr-3 font-medium">Online stock</th>
                    <th scope="col" className="py-3 pr-3 font-medium">Store stock</th>
                    <th scope="col" className="py-3 pr-3 font-medium">Status</th>
                    <th scope="col" className="py-3 font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {data.items.map((product) => {
                    const status = productStatusBadge(product);
                    return (
                      <tr key={product.id} className="align-middle">
                        <td className="py-3 pr-3">
                          <div className="flex items-center gap-3">
                            <div
                              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500"
                              aria-label="Product image unavailable"
                            >
                              <Package className="h-5 w-5" />
                            </div>
                            <span className="max-w-[200px] font-medium">{product.name}</span>
                          </div>
                        </td>
                        <td className="py-3 pr-3 font-mono text-xs">{product.sku}</td>
                        <td className="py-3 pr-3">{product.category}</td>
                        <td className="py-3 pr-3 font-mono">{money(product.cost_price, data.currency)}</td>
                        <td className="py-3 pr-3 font-mono">{money(product.selling_price, data.currency)}</td>
                        <td className="py-3 pr-3 font-medium">{product.available_stock}</td>
                        <td className="py-3 pr-3 text-muted-foreground">
                          {product.online_enabled ? `${product.online_available_quantity} shared` : "—"}
                        </td>
                        <td className="py-3 pr-3 text-muted-foreground">
                          {product.physical_store_enabled ? `${product.physical_store_available_quantity} shared` : "—"}
                        </td>
                        <td className="py-3 pr-3">
                          <Badge variant={status.tone as "outline" | "success" | "warning" | "destructive"}>
                            {status.label}
                          </Badge>
                        </td>
                        <td className="py-3">
                          <div className="flex items-center gap-1">
                            <Button variant="ghost" size="sm" onClick={() => setDetails(product)}>
                              View
                            </Button>
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => {
                                setMutationError(null);
                                setDrawer(product);
                              }}
                              disabled={!sharedInventorySupported}
                            >
                              Edit
                            </Button>
                            {product.is_active ? (
                              archiveConfirmation === product.id ? (
                                <>
                                  <Button
                                    variant="destructive"
                                    size="sm"
                                    onClick={() => archiveMutation.mutate(product.id)}
                                    disabled={archiveMutation.isPending}
                                  >
                                    Confirm
                                  </Button>
                                  <Button variant="ghost" size="sm" onClick={() => setArchiveConfirmation(null)}>
                                    Cancel
                                  </Button>
                                </>
                              ) : (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  aria-label={`Archive ${product.name}`}
                                  onClick={() => setArchiveConfirmation(product.id)}
                                >
                                  <Archive className="h-4 w-4" />
                                </Button>
                              )
                            ) : (
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => restoreMutation.mutate(product.id)}
                                disabled={restoreMutation.isPending || !sharedInventorySupported}
                              >
                                Restore
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}

          {data.total_items > 0 ? (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t pt-4">
              <p className="text-sm text-muted-foreground">
                Page {data.page} of {Math.max(data.total_pages, 1)} · {data.total_items} results
              </p>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  disabled={page <= 1}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((current) => Math.min(data.total_pages, current + 1))}
                  disabled={page >= data.total_pages}
                >
                  Next
                </Button>
              </div>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {drawer ? (
        <ProductForm
          key={drawer === "new" ? "new" : drawer.id}
          product={drawer === "new" ? null : drawer}
          initialValues={drawer === "new" ? emptyForm : formFromProduct(drawer)}
          pending={saveMutation.isPending}
          error={mutationError}
          onClose={() => {
            setDrawer(null);
            setMutationError(null);
          }}
          onSubmit={submitProduct}
        />
      ) : null}
      {details ? (
        <ProductActivityPanel
          product={details}
          currency={data.currency}
          onClose={() => setDetails(null)}
        />
      ) : null}
    </div>
  );
}

function SortableHeader({
  label,
  field,
  current,
  order,
  onSort,
}: {
  label: string;
  field: string;
  current: string;
  order: string;
  onSort: (field: string) => void;
}) {
  const selected = current === field;
  return (
    <th scope="col" className="py-3 pr-3 font-medium">
      <button type="button" className="inline-flex items-center gap-1" onClick={() => onSort(field)}>
        {label}
        {selected ? order === "asc" ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" /> : null}
      </button>
    </th>
  );
}
