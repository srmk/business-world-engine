import { useQuery } from "@tanstack/react-query";

import {
  fetchActiveRetailer,
  fetchCampaigns,
  fetchProducts,
  fetchSharedInventory,
} from "@/services/catalogService";

export function useRetailerQuery() {
  return useQuery({
    queryKey: ["catalog", "retailer"],
    queryFn: fetchActiveRetailer,
  });
}

export function useProductsQuery() {
  return useQuery({
    queryKey: ["catalog", "products"],
    queryFn: fetchProducts,
  });
}

export function useSharedInventoryQuery() {
  return useQuery({
    queryKey: ["catalog", "inventory"],
    queryFn: fetchSharedInventory,
  });
}

export function useCampaignsQuery() {
  return useQuery({
    queryKey: ["catalog", "campaigns"],
    queryFn: fetchCampaigns,
  });
}
