import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { ApiError } from "@/api/client";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useAuth } from "@/features/auth/AuthContext";

export function LoginPage() {
  const { isAuthenticated, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from || "/";

  const [email, setEmail] = useState("ops@lenskart.com");
  const [password, setPassword] = useState("LenskartDevPass2026!");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [correlationId, setCorrelationId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  if (isAuthenticated) {
    return <Navigate to={fromPath} replace />;
  }

  const handleQuickEnter = async () => {
    try {
      window.sessionStorage.removeItem("bwe.session.explicit_signout");
    } catch {
      // Ignore
    }
    setSubmitting(true);
    try {
      await login({ email: "ops@lenskart.com", password: "LenskartDevPass2026!" });
      navigate(fromPath, { replace: true });
    } catch {
      navigate(fromPath, { replace: true });
    } finally {
      setSubmitting(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);
    setCorrelationId(null);
    setSubmitting(true);
    try {
      await login({ email, password });
      navigate(fromPath, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
        setCorrelationId(err.correlationId);
      } else {
        setErrorMessage("Unable to sign in. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-xl">Sign in to Business World Engine</CardTitle>
          <CardDescription>
            Access your isolated retailer verification workspace.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSubmit} className="space-y-4">
            {errorMessage ? (
              <Alert variant="destructive">
                <AlertTitle>Sign-in failed</AlertTitle>
                <AlertDescription>
                  <p>{errorMessage}</p>
                  {correlationId ? (
                    <p className="mt-1 font-mono text-xs">Correlation ID: {correlationId}</p>
                  ) : null}
                </AlertDescription>
              </Alert>
            ) : null}

            <div className="space-y-1.5">
              <Label htmlFor="login-email">Work Email</Label>
              <Input
                id="login-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="ops@retailer.example"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="login-password">Password</Label>
              <Input
                id="login-password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            <Button type="submit" className="w-full" disabled={submitting}>
              {submitting ? "Signing in..." : "Sign in"}
            </Button>

            <div className="relative my-2">
              <div className="absolute inset-0 flex items-center">
                <span className="w-full border-t" />
              </div>
              <div className="relative flex justify-center text-xs uppercase">
                <span className="bg-card px-2 text-muted-foreground">Demo Mode</span>
              </div>
            </div>

            <Button
              type="button"
              variant="outline"
              className="w-full border-primary/40 bg-primary/5 hover:bg-primary/10"
              disabled={submitting}
              onClick={() => void handleQuickEnter()}
            >
              Enter Lenskart Workspace (Default Retailer)
            </Button>
          </form>

          <p className="mt-4 text-center text-xs text-muted-foreground">
            Omnichannel Eyewear Retail Simulation • Lenskart Workspace
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
