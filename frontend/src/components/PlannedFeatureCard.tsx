import type { LucideIcon } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

interface PlannedFeatureCardProps {
  title: string;
  subtitle: string;
  icon: LucideIcon;
  backendDomain: string;
  capabilities: string[];
}

export function PlannedFeatureCard({
  title,
  subtitle,
  icon: Icon,
  backendDomain,
  capabilities,
}: PlannedFeatureCardProps) {
  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
            <Icon className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
            <p className="text-sm text-muted-foreground">{subtitle}</p>
          </div>
        </div>
        <Badge variant="warning">Foundation Scaffold • Next Slice</Badge>
      </div>

      <Alert variant="warning">
        <AlertTitle>Feature Not Yet Implemented</AlertTitle>
        <AlertDescription>
          This workspace is scaffolded cleanly in the modular frontend and maps to{" "}
          <code className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs">{backendDomain}</code>.
          No simulated actions are faked in browser memory.
        </AlertDescription>
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle>Planned Capabilities</CardTitle>
          <CardDescription>
            Will connect directly to the FastAPI + SQLite + Gemini backend in upcoming slices.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="list-disc space-y-2 pl-5 text-sm text-muted-foreground">
            {capabilities.map((cap) => (
              <li key={cap}>{cap}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </div>
  );
}
