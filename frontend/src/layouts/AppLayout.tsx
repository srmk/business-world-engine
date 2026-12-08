import {
  Activity,
  Bot,
  FileCheck2,
  FlaskConical,
  Megaphone,
  Menu,
  ShieldAlert,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useHealthQuery, usePlatformStatusQuery } from "@/hooks/useSystemStatus";
import { cn } from "@/utils/format";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Activity;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Dashboard", icon: Activity },
  { to: "/campaigns", label: "Campaigns", icon: Megaphone },
  { to: "/simulations", label: "Simulations", icon: FlaskConical },
  { to: "/shoppers", label: "Autonomous Shoppers", icon: Bot },
  { to: "/findings", label: "Safety & Risk", icon: ShieldAlert },
  { to: "/reports", label: "Verdict & Reports", icon: FileCheck2 },
];

export function AppLayout() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const healthQuery = useHealthQuery();
  const statusQuery = usePlatformStatusQuery();

  const backendHealthy = healthQuery.data?.status === "ok";
  const geminiMode = statusQuery.data?.gemini.active_mode;

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="hidden w-64 shrink-0 border-r bg-card md:flex md:flex-col">
        <div className="border-b px-5 py-4">
          <p className="text-sm font-bold tracking-tight">Business World Engine</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Omnichannel Failure Prevention
          </p>
        </div>
        <nav className="flex-1 space-y-1 p-3" aria-label="Primary Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-accent hover:text-foreground"
                  )
                }
              >
                <Icon className="h-4 w-4" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center justify-between gap-4 border-b bg-card px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="md:hidden"
              aria-label={mobileNavOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileNavOpen}
              aria-controls="mobile-primary-nav"
              onClick={() => setMobileNavOpen((prev) => !prev)}
            >
              {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </Button>
            <span className="text-sm font-semibold md:hidden">Business World Engine</span>
            <Badge variant={backendHealthy ? "success" : "destructive"}>
              {healthQuery.isLoading
                ? "API: Connecting"
                : backendHealthy
                  ? "API: Connected"
                  : "API: Offline"}
            </Badge>
            {geminiMode ? (
              <Badge variant="outline">
                Gemini: {geminiMode === "live" ? "Live" : "Fallback Mode"}
              </Badge>
            ) : null}
          </div>
          <span className="hidden text-xs text-muted-foreground sm:inline">
            Modular Monolith • FastAPI + SQLite + Gemini
          </span>
        </header>

        {mobileNavOpen ? (
          <nav
            id="mobile-primary-nav"
            aria-label="Mobile Navigation"
            className="border-b bg-card p-3 md:hidden"
          >
            <div className="grid gap-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    onClick={() => setMobileNavOpen(false)}
                    className={({ isActive }) =>
                      cn(
                        "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium",
                        isActive
                          ? "bg-primary/10 text-primary"
                          : "text-muted-foreground hover:bg-accent hover:text-foreground"
                      )
                    }
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </NavLink>
                );
              })}
            </div>
          </nav>
        ) : null}

        <main className="mx-auto w-full max-w-6xl flex-1 space-y-6 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
