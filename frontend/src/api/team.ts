import { apiRequest } from "@/api/client";
import type {
  RoleDefinition,
  TeamMember,
  TeamMemberCreateRequest,
  TeamMemberUpdateRequest,
} from "@/types/api";

export async function fetchRoles(): Promise<RoleDefinition[]> {
  return apiRequest<RoleDefinition[]>("/roles");
}

export async function fetchTeamMembers(): Promise<TeamMember[]> {
  return apiRequest<TeamMember[]>("/team/members");
}

export async function addTeamMember(payload: TeamMemberCreateRequest): Promise<TeamMember> {
  return apiRequest<TeamMember>("/team/members", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateTeamMember(
  membershipId: string,
  payload: TeamMemberUpdateRequest
): Promise<TeamMember> {
  return apiRequest<TeamMember>(`/team/members/${membershipId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function removeTeamMember(membershipId: string): Promise<void> {
  await apiRequest<void>(`/team/members/${membershipId}`, {
    method: "DELETE",
  });
}
