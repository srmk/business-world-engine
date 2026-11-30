import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle } from "lucide-react";
import { Link } from "react-router-dom";

import { completeOnboarding, fetchOnboardingStatus } from "@/api/business";
import { ApiError } from "@/api/client";
import { ErrorState, LoadingState } from "@/components/StatusView";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";

export function OnboardingPage() {
  const { activeTenant, hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const canEditBusiness = hasPermission("business:write");

  const statusQuery = useQuery({
    queryKey: ["onboarding", "status", activeTenant?.id],
    queryFn: fetchOnboardingStatus,
  });

  const completeMutation = useMutation({
    mutationFn: completeOnboarding,
    onSuccess: (updated) => {
      queryClient.setQueryData(["onboarding", "status", activeTenant?.id], updated);
    },
  });

  if (statusQuery.isLoading) {
    return <LoadingState label="Loading onboarding progress" />;
  }

  if (statusQuery.error) {
    const err = statusQuery.error;
    return (
      <ErrorState
        title="Unable to load onboarding status"
        message={err instanceof Error ? err.message : "Failed to fetch onboarding progress."}
        correlationId={err instanceof ApiError ? err.correlationId : null}
        onRetry={() => void statusQuery.refetch()}
      />
    );
  }

  const data = statusQuery.data;
  if (!data) {
    return null;
  }

  const readyToComplete = data.completed_steps >= 3 && !data.is_complete;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Retailer Onboarding</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Set up your retailer profile, store/warehouse locations, and sales channels for{" "}
            <span className="font-medium text-foreground">{activeTenant?.name}</span>.
          </p>
        </div>
        <Badge variant={data.is_complete ? "success" : "warning"}>
          {data.is_complete
            ? "ONBOARDING COMPLETE"
            : `${data.completed_steps} / ${data.total_steps} STEPS COMPLETED`}
        </Badge>
      </div>

      {!data.is_complete ? (
        <Alert>
          <AlertTitle>Workspace Accessible During Setup</AlertTitle>
          <AlertDescription>
            You can navigate the workspace while onboarding is in progress. Complete your profile,
            locations, and channels before running verification simulations.
          </AlertDescription>
        </Alert>
      ) : null}

      {completeMutation.error ? (
        <ErrorState
          title="Could not complete onboarding"
          message={
            completeMutation.error instanceof Error
              ? completeMutation.error.message
              : "Onboarding validation failed."
          }
          correlationId={
            completeMutation.error instanceof ApiError
              ? completeMutation.error.correlationId
              : null
          }
        />
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Setup Checklist</CardTitle>
          <CardDescription>
            Each step persists directly to your tenant-isolated configuration.
          </CardDescription>
        </CardHeader>
        <CardContent className="divide-y">
          {data.steps.map((step) => (
            <div
              key={step.key}
              className="flex flex-wrap items-center justify-between gap-4 py-4 first:pt-0 last:pb-0"
            >
              <div className="flex items-start gap-3">
                {step.completed ? (
                  <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
                ) : (
                  <Circle className="mt-0.5 h-5 w-5 shrink-0 text-muted-foreground" />
                )}
                <div>
                  <p className="text-sm font-semibold">{step.title}</p>
                  <p className="text-xs text-muted-foreground">{step.detail}</p>
                </div>
              </div>
              <Link to="/business-profile">
                <Button variant={step.completed ? "outline" : "default"} size="sm">
                  {step.completed ? "Review" : "Configure"}
                </Button>
              </Link>
            </div>
          ))}
        </CardContent>
      </Card>

      {canEditBusiness && !data.is_complete ? (
        <div className="flex items-center justify-end gap-3">
          <Button
            onClick={() => completeMutation.mutate()}
            disabled={!readyToComplete || completeMutation.isPending}
          >
            {completeMutation.isPending ? "Finalizing..." : "Complete Onboarding"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
