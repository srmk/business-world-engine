import { Navigate, useNavigate } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useAuth } from "@/features/auth/AuthContext";

export function RegisterPage() {
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();

  if (isAuthenticated) {
    return <Navigate to="/" replace />;
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-xl">Authentication Create / Signup Detached</CardTitle>
          <CardDescription>
            Account registration is detached in this environment. The platform is pre-loaded with the default Lenskart omnichannel retail simulation workspace.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <Button
            type="button"
            className="w-full"
            onClick={() => navigate("/", { replace: true })}
          >
            Launch Lenskart Retail Simulation Workspace
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            Default Retailer: Lenskart Solutions Ltd • All Dashboards & Simulation Controls Active
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
