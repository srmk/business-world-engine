import { useQuery } from "@tanstack/react-query";

import {
  fetchActiveRetailer,
  fetchCampaigns,
  fetchProducts,
  fetchSharedInventory,
} from "@/services/catalogService";

export function useRetailerQuery(enabled = true) {
  return useQuery({
    queryKey: ["catalog", "retailer"],
    queryFn: fetchActiveRetailer,
    enabled,
  });
}

export function useProductsQuery(enabled = true) {
  return useQuery({
    queryKey: ["catalog", "products"],
    queryFn: fetchProducts,
    enabled,
  });
}

export function useSharedInventoryQuery(enabled = true) {
  return useQuery({
    queryKey: ["catalog", "inventory"],
    queryFn: fetchSharedInventory,
    enabled,
  });
}

export function useCampaignsQuery(enabled = true) {
  return useQuery({
    queryKey: ["campaigns"],
    queryFn: fetchCampaigns,
    enabled,
  });
}
