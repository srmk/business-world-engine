import { apiRequest } from "@/api/client";
import type {
  BusinessConfigurationDetail,
  BusinessConfigurationSummary,
  BusinessConfigurationVersion,
  BusinessPolicyPayload,
  CampaignDetail,
  CampaignSummary,
  CampaignVersion,
  ConfigurationCompareResult,
} from "@/types/api";

export async function fetchConfigurations(): Promise<BusinessConfigurationSummary[]> {
  return apiRequest<BusinessConfigurationSummary[]>("/business-configurations");
}

export async function fetchConfigurationDetail(
  configurationId: string
): Promise<BusinessConfigurationDetail> {
  return apiRequest<BusinessConfigurationDetail>(`/business-configurations/${configurationId}`);
}

export async function createConfiguration(payload: {
  name: string;
  description: string;
  change_reason: string;
  policy_payload: BusinessPolicyPayload;
}): Promise<BusinessConfigurationDetail> {
  return apiRequest<BusinessConfigurationDetail>("/business-configurations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createConfigurationVersion(
  configurationId: string,
  payload: {
    change_reason: string;
    source_version_id?: string | null;
    policy_payload?: BusinessPolicyPayload | null;
  }
): Promise<BusinessConfigurationVersion> {
  return apiRequest<BusinessConfigurationVersion>(
    `/business-configurations/${configurationId}/versions`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function updateDraftConfigurationVersion(
  configurationId: string,
  versionId: string,
  payload: {
    change_reason: string;
    policy_payload: BusinessPolicyPayload;
  }
): Promise<BusinessConfigurationVersion> {
  return apiRequest<BusinessConfigurationVersion>(
    `/business-configurations/${configurationId}/versions/${versionId}`,
    {
      method: "PUT",
      body: JSON.stringify(payload),
    }
  );
}

export async function publishConfigurationVersion(
  configurationId: string,
  versionId: string,
  changeReason?: string
): Promise<BusinessConfigurationVersion> {
  return apiRequest<BusinessConfigurationVersion>(
    `/business-configurations/${configurationId}/versions/${versionId}/publish`,
    {
      method: "POST",
      body: JSON.stringify({ change_reason: changeReason || null }),
    }
  );
}

export async function compareConfigurationVersions(
  configurationId: string,
  fromVersion: number,
  toVersion: number
): Promise<ConfigurationCompareResult> {
  return apiRequest<ConfigurationCompareResult>(
    `/business-configurations/${configurationId}/compare?from_version=${fromVersion}&to_version=${toVersion}`
  );
}

export async function fetchCampaigns(): Promise<CampaignSummary[]> {
  return apiRequest<CampaignSummary[]>("/campaigns");
}

export async function fetchCampaignDetail(campaignId: string): Promise<CampaignDetail> {
  return apiRequest<CampaignDetail>(`/campaigns/${campaignId}`);
}

export async function createCampaign(payload: {
  name: string;
  description: string;
  business_configuration_version_id: string;
  target_channel_codes: string[];
  target_location_codes: string[];
  promotion_codes: string[];
  coupon_codes: string[];
  change_reason: string;
}): Promise<CampaignDetail> {
  return apiRequest<CampaignDetail>("/campaigns", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function publishCampaignVersion(
  campaignId: string,
  versionId: string
): Promise<CampaignVersion> {
  return apiRequest<CampaignVersion>(
    `/campaigns/${campaignId}/versions/${versionId}/publish`,
    {
      method: "POST",
      body: JSON.stringify({}),
    }
  );
}
