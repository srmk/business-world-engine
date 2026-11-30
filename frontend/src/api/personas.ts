import { apiRequest } from "@/api/client";
import type {
  PersonaCategory,
  PersonaCategoryInfo,
  PersonaGenerateResponse,
  PersonaPayload,
  PersonaRecord,
} from "@/types/api";

export async function fetchPersonaCategories(): Promise<PersonaCategoryInfo[]> {
  return apiRequest<PersonaCategoryInfo[]>("/personas/categories");
}

export async function fetchPersonas(params?: {
  category?: string;
  selectedOnly?: boolean;
}): Promise<PersonaRecord[]> {
  const search = new URLSearchParams();
  if (params?.category) {
    search.set("category", params.category);
  }
  if (params?.selectedOnly) {
    search.set("selected_only", "true");
  }
  const qs = search.toString();
  return apiRequest<PersonaRecord[]>(`/personas${qs ? `?${qs}` : ""}`);
}

export async function generatePersonas(payload: {
  categories: PersonaCategory[];
  count: number;
  mode: "deterministic_fixture" | "ai_claude";
  seed?: number | null;
  retailer_context?: string;
  save_to_library: boolean;
}): Promise<PersonaGenerateResponse> {
  return apiRequest<PersonaGenerateResponse>("/personas/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function createPersona(
  persona: PersonaPayload,
  isSelected = true
): Promise<PersonaRecord> {
  return apiRequest<PersonaRecord>("/personas", {
    method: "POST",
    body: JSON.stringify({ persona, is_selected: isSelected }),
  });
}

export async function updatePersona(
  personaId: string,
  persona: PersonaPayload,
  isSelected?: boolean
): Promise<PersonaRecord> {
  return apiRequest<PersonaRecord>(`/personas/${personaId}`, {
    method: "PUT",
    body: JSON.stringify({ persona, is_selected: isSelected ?? null }),
  });
}

export async function togglePersonaSelection(
  personaId: string,
  isSelected: boolean
): Promise<PersonaRecord> {
  return apiRequest<PersonaRecord>(`/personas/${personaId}/selection`, {
    method: "PATCH",
    body: JSON.stringify({ is_selected: isSelected }),
  });
}
