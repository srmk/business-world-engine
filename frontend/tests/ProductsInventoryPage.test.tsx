import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProductsInventoryPage } from "@/pages/ProductsInventoryPage";
import {
  createManagedProduct,
  fetchManagedProducts,
} from "@/services/catalogService";
import type { ProductCatalogPage } from "@/types/api";

vi.mock("@/app/AuthProvider", () => ({
  useAuth: () => ({ user: { is_demo: true } }),
}));

vi.mock("@/services/catalogService", () => ({
  archiveManagedProduct: vi.fn(),
  createManagedProduct: vi.fn(),
  downloadManagedProductsCsv: vi.fn(),
  fetchManagedProducts: vi.fn(),
  fetchProductActivity: vi.fn(),
  importManagedProducts: vi.fn(),
  restoreManagedProduct: vi.fn(),
  updateManagedProduct: vi.fn(),
}));

const catalog: ProductCatalogPage = {
  items: [
    {
      id: "product-1",
      sku: "US-FASH-001",
      name: "Selvedge Slim-Fit Indigo Jeans",
      category: "Denim",
      description: "Indigo denim",
      cost_price: "1150.00",
      selling_price: "2499.00",
      minimum_margin_percent: "56.43",
      normal_price_min: "1799.00",
      normal_price_max: "3499.00",
      available_stock: 5,
      total_stock: 5,
      reserved_quantity: 0,
      allocated_quantity: 0,
      safety_buffer: 5,
      online_enabled: true,
      physical_store_enabled: true,
      online_available_quantity: 5,
      physical_store_available_quantity: 5,
      is_active: true,
      created_at: "2026-01-01T00:00:00Z",
      updated_at: "2026-01-01T00:00:00Z",
    },
  ],
  page: 1,
  page_size: 10,
  total_items: 1,
  total_pages: 1,
  categories: ["Denim"],
  retailer_name: "UrbanStyle",
  currency: "INR",
  shared_inventory_enabled: true,
  summary: {
    total_products: 20,
    total_stock_units: 100,
    low_stock_products: 1,
    out_of_stock_products: 0,
    inventory_value: "120000.00",
  },
};

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <ProductsInventoryPage />
    </QueryClientProvider>
  );
}

describe("ProductsInventoryPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(fetchManagedProducts).mockResolvedValue(catalog);
    vi.mocked(createManagedProduct).mockResolvedValue(catalog.items[0]);
  });

  it("renders backend inventory and submits product creation to the catalog API", async () => {
    renderPage();

    expect(await screen.findByText("Selvedge Slim-Fit Indigo Jeans")).toBeInTheDocument();
    expect(screen.getByText("100")).toBeInTheDocument();
    expect(screen.getAllByText("5 shared")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: /add product/i }));
    expect(await screen.findByRole("dialog", { name: /add product/i })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/product name/i), {
      target: { value: "New Linen Shirt" },
    });
    fireEvent.change(screen.getByLabelText(/^sku/i), { target: { value: "NEW-001" } });
    fireEvent.change(screen.getByLabelText(/^category/i), {
      target: { value: "Shirts" },
    });
    fireEvent.change(screen.getByLabelText(/product cost/i), { target: { value: "500.00" } });
    fireEvent.change(screen.getByLabelText(/^selling price/i), {
      target: { value: "1000.00" },
    });
    fireEvent.change(screen.getByLabelText(/minimum permitted margin/i), {
      target: { value: "20.00" },
    });
    fireEvent.change(screen.getByLabelText(/normal price range — minimum/i), {
      target: { value: "600.00" },
    });
    fireEvent.change(screen.getByLabelText(/normal price range — maximum/i), {
      target: { value: "1200.00" },
    });

    fireEvent.click(screen.getByRole("button", { name: /create product/i }));

    await waitFor(() => {
      expect(createManagedProduct).toHaveBeenCalledWith(
        expect.objectContaining({
          sku: "NEW-001",
          name: "New Linen Shirt",
          category: "Shirts",
          available_stock: 0,
          safety_buffer: 0,
          cost_price: "500.00",
          selling_price: "1000.00",
          online_enabled: true,
          physical_store_enabled: true,
        })
      );
    });
  });
});
