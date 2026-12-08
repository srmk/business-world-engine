import { useAuth } from "@/app/AuthProvider";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Account identity and workspace context.
        </p>
      </div>
      <Alert variant="warning">
        <AlertTitle>Settings management is not available yet</AlertTitle>
        <AlertDescription>
          This page is read-only. Account or business changes are not submitted from this workspace.
        </AlertDescription>
      </Alert>
      <Card>
        <CardHeader>
          <CardTitle>Current account</CardTitle>
          <CardDescription>Identity returned by the authenticated account API.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <p className="text-muted-foreground">Name</p>
            <p className="mt-1 font-medium">{user?.full_name ?? "Unavailable"}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Email</p>
            <p className="mt-1 font-medium">{user?.email ?? "Unavailable"}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Business</p>
            <p className="mt-1 font-medium">{user?.company_name ?? "Unavailable"}</p>
          </div>
          <div>
            <p className="text-muted-foreground">Role</p>
            <p className="mt-1 font-medium">{user?.role ?? "Unavailable"}</p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
