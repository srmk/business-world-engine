import {
  Activity,
  Bell,
  Bot,
  Building2,
  FileCheck2,
  FlaskConical,
  LogOut,
  Megaphone,
  Menu,
  Package,
  ShieldAlert,
  ShieldCheck,
  Settings,
  X,
} from "lucide-react";
import { useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";

import { useAuth } from "@/app/AuthProvider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useRetailerQuery } from "@/hooks/useCatalog";
import { useHealthQuery } from "@/hooks/useSystemStatus";
import { getOnboardingState } from "@/services/onboardingService";
import { cn } from "@/utils/format";

interface NavItem {
  to: string;
  label: string;
  icon: typeof Activity;
}

const NAV_ITEMS: NavItem[] = [
  { to: "/", label: "Overview", icon: Activity },
  { to: "/environment", label: "Business Environment", icon: Building2 },
  { to: "/products", label: "Products & Inventory", icon: Package },
  { to: "/campaigns", label: "Campaign Builder", icon: Megaphone },
  { to: "/shoppers", label: "AI Shoppers", icon: Bot },
  { to: "/simulations", label: "Simulations", icon: FlaskConical },
  { to: "/findings", label: "Findings", icon: ShieldAlert },
  { to: "/reports", label: "Reports", icon: FileCheck2 },
  { to: "/settings", label: "Settings", icon: Settings },
];

function getPageTitle(pathname: string) {
  if (pathname === "/") return "Business Overview";
  if (pathname.startsWith("/environment")) return "Business Environment";
  if (pathname.startsWith("/products")) return "Products & Inventory";
  if (pathname.startsWith("/campaigns")) return "Campaign Builder";
  if (pathname.startsWith("/shoppers")) return "AI Shoppers";
  if (pathname.startsWith("/simulations")) return "Simulations";
  if (pathname.startsWith("/findings")) return "Findings";
  if (pathname.startsWith("/reports")) return "Reports";
  if (pathname.startsWith("/settings")) return "Settings";
  return "Business World Engine";
}

function NavigationLinks({ mobile, onNavigate }: { mobile?: boolean; onNavigate?: () => void }) {
  return (
    <div className="grid gap-1">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === "/"}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary/10 text-primary"
                  : "text-muted-foreground hover:bg-accent hover:text-foreground",
                mobile ? "min-h-11" : ""
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span>{item.label}</span>
          </NavLink>
        );
      })}
    </div>
  );
}

export function AppLayout() {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const healthQuery = useHealthQuery();
  const retailerQuery = useRetailerQuery(Boolean(user?.is_demo));
  const onboardingQuery = useQuery({
    queryKey: ["onboarding", "profile-summary"],
    queryFn: getOnboardingState,
    enabled: Boolean(user),
  });

  const retailerName = user?.is_demo
    ? retailerQuery.data?.name ?? "UrbanStyle"
    : onboardingQuery.data?.configuration.business_name ??
      onboardingQuery.data?.retailer_name ??
      user?.company_name ??
      "Business";
  const environmentLabel = user?.is_demo
    ? "Demo environment"
    : user?.onboarding_completed
      ? "Configured environment"
      : "Setup required";

  async function handleLogout() {
    setLogoutError(null);
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (reason) {
      setLogoutError(reason instanceof Error ? reason.message : "Unable to end your session.");
      navigate("/login", { replace: true });
    }
  }

  function renderAccountMenu() {
    return (
      <details className="relative">
        <summary
          aria-label="Open account menu"
          className="flex cursor-pointer list-none items-center gap-2 rounded-md p-1.5 hover:bg-accent [&::-webkit-details-marker]:hidden"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
            {user?.full_name?.slice(0, 1).toUpperCase() ?? "U"}
          </span>
          <span className="hidden max-w-36 truncate text-sm font-medium lg:inline">
            {user?.full_name ?? "Account"}
          </span>
        </summary>
        <div className="absolute right-0 z-30 mt-2 w-64 rounded-lg border bg-card p-3 shadow-lg">
          <p className="truncate text-sm font-semibold">{user?.full_name ?? "Account"}</p>
          <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
          <p className="mt-2 text-xs text-muted-foreground">{user?.role}</p>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="mt-2 w-full justify-start"
            onClick={handleLogout}
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </Button>
        </div>
      </details>
    );
  }

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <aside className="hidden w-64 shrink-0 border-r bg-card md:flex md:flex-col">
        <div className="flex items-center gap-3 border-b px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-950 text-emerald-300">
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-bold tracking-tight">Business World Engine</p>
            <p className="mt-0.5 truncate text-xs text-muted-foreground">
              Retail readiness platform
            </p>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto p-3" aria-label="Primary Navigation">
          <NavigationLinks />
        </nav>
        <div className="border-t p-4">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground">
            Current retailer
          </p>
          <p className="mt-1 truncate text-sm font-semibold">{retailerName}</p>
          {user?.is_demo ? <Badge variant="outline" className="mt-1">Demo</Badge> : null}
          <div className="mt-3 flex items-center gap-2">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold">
              {user?.full_name?.slice(0, 1).toUpperCase() ?? "U"}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{user?.full_name ?? "Account"}</p>
              <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="mt-2 w-full justify-start"
            onClick={handleLogout}
          >
            <LogOut className="h-4 w-4" />
            Sign out
          </Button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex min-h-16 items-center justify-between gap-3 border-b bg-card px-4 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="md:hidden"
              aria-label={mobileNavOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={mobileNavOpen}
              aria-controls="mobile-primary-nav"
              onClick={() => setMobileNavOpen((previous) => !previous)}
            >
              {mobileNavOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </Button>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-semibold sm:text-base">
                {getPageTitle(location.pathname)}
              </h1>
              <p className="hidden truncate text-xs text-muted-foreground sm:block">
                {retailerName}
              </p>
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <Badge variant={user?.is_demo ? "success" : "outline"} className="hidden sm:inline-flex">
              {environmentLabel}
            </Badge>
            <Badge
              variant={healthQuery.data?.status === "ok" ? "success" : "warning"}
              className="hidden lg:inline-flex"
              title="Business World Engine backend health; this is not a retailer-system connection."
            >
              {healthQuery.isLoading
                ? "Backend connecting"
                : healthQuery.data?.status === "ok"
                  ? "Backend connected"
                  : "Backend unavailable"}
            </Badge>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label="Notifications are not available yet"
              title="Notifications are not available yet"
              disabled
            >
              <Bell className="h-4 w-4" />
            </Button>
            {renderAccountMenu()}
          </div>
        </header>

        {logoutError ? (
          <p role="status" className="px-4 pt-3 text-sm text-amber-800 sm:px-6">
            Your local session ended, but the server could not confirm sign out: {logoutError}
          </p>
        ) : null}

        {mobileNavOpen ? (
          <nav
            id="mobile-primary-nav"
            aria-label="Mobile Navigation"
            className="border-b bg-card p-3 md:hidden"
          >
            <NavigationLinks mobile onNavigate={() => setMobileNavOpen(false)} />
            <div className="mt-3 border-t pt-3">
              <p className="text-sm font-semibold">{retailerName}</p>
              <p className="text-xs text-muted-foreground">{user?.full_name}</p>
              <Button
                type="button"
                variant="ghost"
                size="sm"
                className="mt-2 w-full justify-start"
                onClick={handleLogout}
              >
                <LogOut className="h-4 w-4" />
                Sign out
              </Button>
            </div>
          </nav>
        ) : null}

        <main className="mx-auto w-full max-w-[1440px] flex-1 space-y-6 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
