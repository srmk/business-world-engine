import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Sparkles, Users } from "lucide-react";

import { EmptyState, ErrorState, LoadingState } from "@/components/StatusView";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApiError } from "@/services/apiClient";
import { fetchPersonas, fetchShoppers, generatePersonaCohort } from "@/services/catalogService";

export function ShoppersWorkspace() {
  const queryClient = useQueryClient();

  const personasQuery = useQuery({
    queryKey: ["personas"],
    queryFn: fetchPersonas,
  });

  const shoppersQuery = useQuery({
    queryKey: ["shoppers"],
    queryFn: fetchShoppers,
  });

  const generateMutation = useMutation({
    mutationFn: () => generatePersonaCohort(),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["personas"] });
      void queryClient.invalidateQueries({ queryKey: ["shoppers"] });
    },
  });

  const personas = Array.isArray(personasQuery.data) ? personasQuery.data : [];
  const shoppers = Array.isArray(shoppersQuery.data) ? shoppersQuery.data : [];
  const isLoading = personasQuery.isLoading || shoppersQuery.isLoading;
  const queryError = personasQuery.error ?? shoppersQuery.error;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <Bot className="h-6 w-6 text-primary" />
            Gemini Autonomous Shoppers
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Generate and persist 4 behavioral shopper personas and 20 synthetic shoppers (5 per
            persona) in SQLite. Decisions occur dynamically at simulation runtime.
          </p>
        </div>
        <Button
          size="sm"
          onClick={() => generateMutation.mutate()}
          disabled={generateMutation.isPending}
        >
          <Sparkles className="h-4 w-4" />
          {generateMutation.isPending ? "Generating Cohort..." : "Generate 4 Personas & 20 Shoppers"}
        </Button>
      </div>

      {isLoading ? (
        <LoadingState label="Loading persisted personas and synthetic shoppers" />
      ) : queryError ? (
        <ErrorState
          title="Unable to load shopper personas"
          message={queryError instanceof Error ? queryError.message : "Failed to fetch personas."}
          correlationId={queryError instanceof ApiError ? queryError.correlationId : null}
          onRetry={() => {
            void personasQuery.refetch();
            void shoppersQuery.refetch();
          }}
        />
      ) : personas.length === 0 ? (
        <EmptyState
          title="No personas generated yet"
          description="Generate the 4 Gemini personas (Coupon Stacker, Cross-Channel Returner, Flash Buyer, Normal Shopper) with 20 synthetic shoppers."
        />
      ) : (
        <div className="space-y-6">
          <div className="grid gap-4 md:grid-cols-2">
            {personas.map((persona) => (
              <Card key={persona.id}>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-base">{persona.name}</CardTitle>
                    <div className="flex items-center gap-2">
                      <Badge variant={persona.adversarial ? "warning" : "success"}>
                        {persona.adversarial ? "Adversarial" : "Realistic"}
                      </Badge>
                      <Badge variant="outline">{persona.shopper_count} Shoppers</Badge>
                    </div>
                  </div>
                  <CardDescription className="font-mono text-xs">
                    {persona.persona_id} • {persona.preferred_channel}
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-2 text-xs">
                  <p>
                    <span className="font-semibold">Goal:</span> {persona.shopping_goal}
                  </p>
                  <p className="text-muted-foreground">{persona.behaviour_description}</p>
                  {persona.potential_business_risks.length > 0 ? (
                    <div className="pt-1">
                      <span className="font-semibold">Risks to Explore:</span>
                      <ul className="mt-1 list-disc pl-4 text-muted-foreground">
                        {persona.potential_business_risks.map((risk) => (
                          <li key={risk}>{risk}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ))}
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Users className="h-4 w-4 text-primary" />
                Synthetic Shoppers ({shoppers.length})
              </CardTitle>
              <CardDescription>
                Persisted shopper accounts with distinct customer IDs, profiles, and goals (no
                scripted journeys).
              </CardDescription>
            </CardHeader>
            <CardContent className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b text-muted-foreground">
                  <tr>
                    <th className="py-2 pr-3">Customer ID</th>
                    <th className="py-2 pr-3">Name</th>
                    <th className="py-2 pr-3">Persona</th>
                    <th className="py-2 pr-3">Channel</th>
                    <th className="py-2 pr-3">Objective</th>
                    <th className="py-2">Loyalty Pts</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {shoppers.map((s) => (
                    <tr key={s.id}>
                      <td className="py-2 pr-3 font-mono font-semibold">{s.customer_id}</td>
                      <td className="py-2 pr-3">{s.display_name}</td>
                      <td className="py-2 pr-3">
                        <Badge variant="outline">{s.persona_name}</Badge>
                      </td>
                      <td className="py-2 pr-3 font-mono">{s.preferred_channel}</td>
                      <td className="py-2 pr-3 text-muted-foreground">{s.shopping_objective}</td>
                      <td className="py-2 font-mono">{s.loyalty_points_balance}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
