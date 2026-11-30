import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  Blocks,
  Building2,
  FileBarChart2,
  FlaskConical,
  Layers,
  ListChecks,
  LogOut,
  Menu,
  ShieldAlert,
  SlidersHorizontal,
  UserCog,
  Users,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";

import { fetchOnboardingStatus } from "@/api/business";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useAuth } from "@/features/auth/AuthContext";
import { cn } from "@/lib/utils";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Activity;
  available: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "System Status", icon: Activity, available: true },
  { to: "/onboarding", label: "Onboarding", icon: Blocks, available: true },
  { to: "/business-profile", label: "Business & Stores", icon: Building2, available: true },
  { to: "/team", label: "Team & Roles", icon: UserCog, available: true },
  { to: "/integrations", label: "Integrations & Snapshots", icon: Layers, available: true },
  { to: "/configuration", label: "Business Policies", icon: SlidersHorizontal, available: true },
  { to: "/customer-studio", label: "Customer Studio", icon: Users, available: true },
  { to: "/scenarios", label: "Scenario Engine", icon: ListChecks, available: true },
  { to: "/simulations", label: "Simulations", icon: FlaskConical, available: true },
  { to: "/findings", label: "Findings & Readiness", icon: ShieldAlert, available: true },
  { to: "/reports", label: "Reports & BI", icon: FileBarChart2, available: true },
];

export function AppShell() {
  const { user, activeTenant, tenants, switchTenant, logout } = useAuth();
  const [mobileNavOpen, setMobileNavOpen] = useState(false);

  const onboardingQuery = useQuery({
    queryKey: ["onboarding", "status", activeTenant?.id],
    queryFn: fetchOnboardingStatus,
    enabled: Boolean(activeTenant),
  });

  const showOnboardingBanner =
    onboardingQuery.data && !onboardingQuery.data.is_complete;

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="hidden w-64 shrink-0 border-r bg-card md:flex md:flex-col">
        <div className="border-b px-5 py-4">
          <p className="text-sm font-bold tracking-tight">Business World Engine</p>
          <p className="mt-0.5 truncate text-xs text-muted-foreground">
            {activeTenant?.name ?? "Retail Workspace"}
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
                    "flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:bg-accent hover:text-foreground"
                  )
                }
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" />
                  <span>{item.label}</span>
                </span>
                {!item.available ? (
                  <Badge variant="secondary" className="text-[10px]">
                    Planned
                  </Badge>
                ) : null}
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
            {tenants.length > 1 && activeTenant ? (
              <Select
                aria-label="Switch Tenant"
                className="h-8 w-48"
                value={activeTenant.id}
                onChange={(e) => void switchTenant(e.target.value)}
              >
                {tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.role_name})
                  </option>
                ))}
              </Select>
            ) : activeTenant ? (
              <Badge variant="outline">
                {activeTenant.name} • {activeTenant.role_name}
              </Badge>
            ) : null}
          </div>

          <div className="flex items-center gap-3">
            {user ? (
              <span className="hidden text-xs text-muted-foreground sm:inline">
                {user.full_name} ({user.email})
              </span>
            ) : null}
            <Button variant="ghost" size="sm" onClick={() => void logout()}>
              <LogOut className="h-4 w-4" />
              Sign out
            </Button>
          </div>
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

        <main className="mx-auto w-full max-w-5xl flex-1 space-y-6 p-4 sm:p-6">
          {showOnboardingBanner ? (
            <Alert>
              <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  Retailer onboarding is in progress ({onboardingQuery.data.completed_steps}/
                  {onboardingQuery.data.total_steps} steps completed).
                </span>
                <Link to="/onboarding" className="font-medium text-primary hover:underline">
                  Continue onboarding
                </Link>
              </AlertDescription>
            </Alert>
          ) : null}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
