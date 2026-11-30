import { apiRequest } from "@/api/client";
import type {
  BusinessLocation,
  BusinessProfile,
  BusinessProfileUpsertRequest,
  ChannelCreateRequest,
  LocationCreateRequest,
  OnboardingStatus,
  SalesChannel,
} from "@/types/api";

export async function fetchBusinessProfile(): Promise<BusinessProfile | null> {
  return apiRequest<BusinessProfile | null>("/business-profile");
}

export async function saveBusinessProfile(
  payload: BusinessProfileUpsertRequest
): Promise<BusinessProfile> {
  return apiRequest<BusinessProfile>("/business-profile", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export async function fetchOnboardingStatus(): Promise<OnboardingStatus> {
  return apiRequest<OnboardingStatus>("/onboarding/status");
}

export async function completeOnboarding(): Promise<OnboardingStatus> {
  return apiRequest<OnboardingStatus>("/onboarding/complete", {
    method: "POST",
  });
}

export async function fetchLocations(): Promise<BusinessLocation[]> {
  return apiRequest<BusinessLocation[]>("/locations");
}

export async function createLocation(payload: LocationCreateRequest): Promise<BusinessLocation> {
  return apiRequest<BusinessLocation>("/locations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchChannels(): Promise<SalesChannel[]> {
  return apiRequest<SalesChannel[]>("/channels");
}

export async function createChannel(payload: ChannelCreateRequest): Promise<SalesChannel> {
  return apiRequest<SalesChannel>("/channels", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function linkChannelToLocation(
  channelId: string,
  locationId: string
): Promise<void> {
  await apiRequest(`/channels/${channelId}/locations`, {
    method: "POST",
    body: JSON.stringify({ location_id: locationId, priority: 1 }),
  });
}
