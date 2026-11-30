import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { ApiError } from "@/api/client";
import {
  createPersona,
  fetchPersonaCategories,
  fetchPersonas,
  generatePersonas,
  togglePersonaSelection,
  updatePersona,
} from "@/api/personas";
import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import type { PersonaCategory, PersonaPayload, PersonaRecord } from "@/types/api";

export function CustomerStudioPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const canWrite = hasPermission("personas:write");
  const canGenerate = hasPermission("personas:generate");

  const [selectedCategories, setSelectedCategories] = useState<PersonaCategory[]>([
    "coupon_stacking",
    "last_item_competitor",
    "baseline_normal",
  ]);
  const [count, setCount] = useState(3);
  const [mode, setMode] = useState<"deterministic_fixture" | "ai_claude">(
    "deterministic_fixture"
  );
  const [seed, setSeed] = useState(42);
  const [retailerContext, setRetailerContext] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [previewBatch, setPreviewBatch] = useState<{
    provider: string;
    modelName: string;
    promptVersion: string;
    personas: PersonaPayload[];
  } | null>(null);

  const [editingRecord, setEditingRecord] = useState<PersonaRecord | null>(null);
  const [editDraft, setEditDraft] = useState<PersonaPayload | null>(null);

  const categoriesQuery = useQuery({
    queryKey: ["personas", "categories"],
    queryFn: fetchPersonaCategories,
  });

  const personasQuery = useQuery({
    queryKey: ["personas", "list", activeTenant?.id, categoryFilter],
    queryFn: () => fetchPersonas({ category: categoryFilter || undefined }),
  });

  const generateMutation = useMutation({
    mutationFn: generatePersonas,
    onSuccess: (res) => {
      if (!res.saved_to_library) {
        setPreviewBatch({
          provider: res.provider,
          modelName: res.model_name,
          promptVersion: res.prompt_version,
          personas: res.generated_personas,
        });
      } else {
        setPreviewBatch(null);
      }
      void queryClient.invalidateQueries({ queryKey: ["personas", "list"] });
    },
  });

  const savePreviewMutation = useMutation({
    mutationFn: (payload: PersonaPayload) => createPersona(payload, true),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["personas", "list"] });
    },
  });

  const updatePersonaMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: PersonaPayload }) =>
      updatePersona(id, payload),
    onSuccess: () => {
      setEditingRecord(null);
      setEditDraft(null);
      void queryClient.invalidateQueries({ queryKey: ["personas", "list"] });
    },
  });

  const selectionMutation = useMutation({
    mutationFn: ({ id, selected }: { id: string; selected: boolean }) =>
      togglePersonaSelection(id, selected),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["personas", "list"] });
    },
  });

  if (personasQuery.isLoading || categoriesQuery.isLoading) {
    return <LoadingState label="Loading Customer Behavior Studio" />;
  }

  const loadError = personasQuery.error ?? categoriesQuery.error;
  if (loadError) {
    return (
      <ErrorState
        title="Unable to load Customer Studio"
        message={loadError instanceof Error ? loadError.message : "Failed to load personas."}
        correlationId={loadError instanceof ApiError ? loadError.correlationId : null}
        onRetry={() => void personasQuery.refetch()}
      />
    );
  }

  const categories = categoriesQuery.data ?? [];
  const personas = personasQuery.data ?? [];

  const toggleCategory = (cat: PersonaCategory) => {
    setSelectedCategories((prev) =>
      prev.includes(cat) ? prev.filter((item) => item !== cat) : [...prev, cat]
    );
  };

  const handleGenerate = (saveToLibrary: boolean) => {
    if (selectedCategories.length === 0) return;
    generateMutation.mutate({
      categories: selectedCategories,
      count,
      mode,
      seed,
      retailer_context: retailerContext,
      save_to_library: saveToLibrary,
    });
  };

  const handleSaveEdit = (e: FormEvent) => {
    e.preventDefault();
    if (!editingRecord || !editDraft) return;
    updatePersonaMutation.mutate({ id: editingRecord.id, payload: editDraft });
  };

  const actionError =
    generateMutation.error ??
    savePreviewMutation.error ??
    updatePersonaMutation.error ??
    selectionMutation.error;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">AI Customer Behavior Studio</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Generate, preview, customize, and select behavioral shopper profiles for omnichannel
          verification.
        </p>
      </div>

      {actionError ? (
        <ErrorState
          title="Persona studio action failed"
          message={actionError instanceof Error ? actionError.message : "Operation failed."}
          correlationId={actionError instanceof ApiError ? actionError.correlationId : null}
        />
      ) : null}

      {canGenerate ? (
        <Card>
          <CardHeader>
            <CardTitle>Generate Behavioral Personas</CardTitle>
            <CardDescription>
              Bounded batch generation (1–10 personas) validated against strict Pydantic behavioral
              schemas.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="gen-mode">Generation Provider</Label>
                <Select
                  id="gen-mode"
                  value={mode}
                  onChange={(e) =>
                    setMode(e.target.value as "deterministic_fixture" | "ai_claude")
                  }
                >
                  <option value="deterministic_fixture">Deterministic Fixture (Offline)</option>
                  <option value="ai_claude">Claude AI Provider</option>
                </Select>
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="gen-count">Count (1–10)</Label>
                <Input
                  id="gen-count"
                  type="number"
                  min={1}
                  max={10}
                  value={count}
                  onChange={(e) => setCount(Math.max(1, Math.min(10, Number(e.target.value) || 1)))}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="gen-seed">Reproducibility Seed</Label>
                <Input
                  id="gen-seed"
                  type="number"
                  value={seed}
                  onChange={(e) => setSeed(Number(e.target.value) || 0)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="gen-context">Retailer Context (Optional)</Label>
                <Input
                  id="gen-context"
                  placeholder="e.g. Holiday flash sale"
                  value={retailerContext}
                  onChange={(e) => setRetailerContext(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-2">
              <Label>Persona Categories</Label>
              <div className="grid gap-2 md:grid-cols-3">
                {categories.map((item) => {
                  const checked = selectedCategories.includes(item.category);
                  return (
                    <label
                      key={item.category}
                      className={`flex cursor-pointer items-start gap-2 rounded-md border p-2.5 text-xs ${
                        checked ? "border-primary bg-primary/5" : ""
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleCategory(item.category)}
                        className="mt-0.5"
                      />
                      <div>
                        <p className="font-mono font-semibold">{item.category}</p>
                        <p className="text-muted-foreground">{item.description}</p>
                      </div>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={selectedCategories.length === 0 || generateMutation.isPending}
                onClick={() => handleGenerate(false)}
              >
                {generateMutation.isPending ? "Generating..." : "Preview Personas"}
              </Button>
              <Button
                type="button"
                disabled={selectedCategories.length === 0 || generateMutation.isPending}
                onClick={() => handleGenerate(true)}
              >
                {generateMutation.isPending ? "Generating..." : "Generate & Save to Library"}
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {previewBatch ? (
        <Card>
          <CardHeader>
            <CardTitle>Generated Preview ({previewBatch.personas.length})</CardTitle>
            <CardDescription>
              Provider: {previewBatch.provider} • Model: {previewBatch.modelName} • Prompt v
              {previewBatch.promptVersion}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {previewBatch.personas.map((persona, idx) => (
              <div
                key={`${persona.name}-${idx}`}
                className="flex flex-wrap items-start justify-between gap-4 rounded-md border p-4 text-sm"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{persona.name}</span>
                    <Badge variant="outline">{persona.category}</Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">{persona.summary}</p>
                  <p className="font-mono text-[11px] text-muted-foreground">
                    Actions: {persona.allowed_action_hints.join(", ")}
                  </p>
                </div>
                {canWrite ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() => savePreviewMutation.mutate(persona)}
                  >
                    Save to Library
                  </Button>
                ) : null}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : null}

      {editingRecord && editDraft ? (
        <Card>
          <CardHeader>
            <CardTitle>Edit Persona — {editingRecord.name}</CardTitle>
            <CardDescription>
              Saving creates a new audited version while preserving earlier versions.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSaveEdit} className="space-y-4">
              <Alert>
                <AlertTitle>Behavioral-First Validation</AlertTitle>
                <AlertDescription>
                  Code snippets, URLs, and sensitive demographic references are rejected by the
                  server.
                </AlertDescription>
              </Alert>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="space-y-1.5">
                  <Label>Persona Name</Label>
                  <Input
                    required
                    value={editDraft.name}
                    onChange={(e) => setEditDraft({ ...editDraft, name: e.target.value })}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Concurrency Aggression (1–10)</Label>
                  <Input
                    type="number"
                    min={1}
                    max={10}
                    value={editDraft.behavioral_traits.concurrency_aggression}
                    onChange={(e) =>
                      setEditDraft({
                        ...editDraft,
                        behavioral_traits: {
                          ...editDraft.behavioral_traits,
                          concurrency_aggression: Number(e.target.value) || 1,
                        },
                      })
                    }
                  />
                </div>
                <div className="space-y-1.5 md:col-span-2">
                  <Label>Summary</Label>
                  <Input
                    required
                    value={editDraft.summary}
                    onChange={(e) => setEditDraft({ ...editDraft, summary: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex gap-2">
                <Button type="submit" size="sm" disabled={updatePersonaMutation.isPending}>
                  Save New Version
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setEditingRecord(null);
                    setEditDraft(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>Saved Persona Library ({personas.length})</CardTitle>
              <CardDescription>
                Select personas to include in upcoming Digital Twin simulation runs.
              </CardDescription>
            </div>
            <Select
              aria-label="Filter by Category"
              className="w-56"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="">All Categories</option>
              {categories.map((c) => (
                <option key={c.category} value={c.category}>
                  {c.category}
                </option>
              ))}
            </Select>
          </div>
        </CardHeader>
        <CardContent>
          {personas.length === 0 ? (
            <EmptyState
              title="No saved personas"
              description="Generate a batch of realistic and adversarial personas above."
            />
          ) : (
            <div className="divide-y rounded-md border">
              {personas.map((persona) => (
                <div
                  key={persona.id}
                  className="flex flex-wrap items-center justify-between gap-4 p-4 text-sm"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold">{persona.name}</span>
                      <Badge variant="outline">{persona.category}</Badge>
                      <Badge variant="secondary">{persona.source_type}</Badge>
                      {persona.active_version ? (
                        <Badge variant="secondary">
                          v{persona.active_version.version_number} •{" "}
                          {persona.active_version.provider}
                        </Badge>
                      ) : null}
                    </div>
                    {persona.active_version ? (
                      <p className="text-xs text-muted-foreground">
                        {persona.active_version.persona_payload.summary}
                      </p>
                    ) : null}
                  </div>

                  <div className="flex items-center gap-2">
                    {canWrite ? (
                      <>
                        <Button
                          variant={persona.is_selected ? "default" : "outline"}
                          size="sm"
                          onClick={() =>
                            selectionMutation.mutate({
                              id: persona.id,
                              selected: !persona.is_selected,
                            })
                          }
                        >
                          {persona.is_selected ? "Selected" : "Select"}
                        </Button>
                        {persona.active_version ? (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => {
                              setEditingRecord(persona);
                              setEditDraft(persona.active_version!.persona_payload);
                            }}
                          >
                            Edit
                          </Button>
                        ) : null}
                      </>
                    ) : (
                      <Badge variant={persona.is_selected ? "success" : "secondary"}>
                        {persona.is_selected ? "Selected" : "Unselected"}
                      </Badge>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
