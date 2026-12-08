import { LoaderCircle } from "lucide-react";
import { type ReactNode } from "react";
import { Navigate, useLocation } from "react-router-dom";

import { Button } from "@/components/ui/button";
import { useAuth } from "@/app/AuthProvider";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { status, error, retrySession } = useAuth();
  const location = useLocation();

  if (status === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center bg-slate-50 px-6 text-slate-600">
        <p className="flex items-center gap-2 text-sm" role="status">
          <LoaderCircle className="h-4 w-4 animate-spin" />
          Restoring your secure session…
        </p>
      </main>
    );
  }

  if (status === "error") {
    return (
      <main className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50 px-6 text-center">
        <p className="max-w-md text-sm text-slate-600" role="alert">
          We couldn’t verify your session: {error}
        </p>
        <Button type="button" onClick={retrySession}>
          Try again
        </Button>
      </main>
    );
  }

  if (status === "anonymous") {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return children;
}
