import { Link } from "react-router-dom";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

export function UnavailableFeaturePage({
  featureName,
  plannedPhase,
}: {
  featureName: string;
  plannedPhase: string;
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{featureName}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <Alert variant="warning">
          <AlertTitle>Feature Unavailable in Phase 1</AlertTitle>
          <AlertDescription>
            This module is scheduled for {plannedPhase} and is intentionally not implemented in the
            Phase 1 foundation release.
          </AlertDescription>
        </Alert>
        <Link to="/">
          <Button variant="outline" size="sm">
            Return to System Status
          </Button>
        </Link>
      </CardContent>
    </Card>
  );
}
