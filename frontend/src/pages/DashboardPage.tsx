import { useLocation } from "react-router-dom";

import { DashboardOverview } from "@/features/dashboard/DashboardOverview";

export function DashboardPage() {
  const location = useLocation();
  const state: unknown = location.state;
  const welcomeMessage =
    typeof state === "object" &&
    state !== null &&
    "welcomeMessage" in state &&
    typeof state.welcomeMessage === "string"
      ? state.welcomeMessage
      : null;

  return (
    <div className="space-y-6">
      {welcomeMessage ? (
        <div
          role="status"
          className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-950"
        >
          {welcomeMessage} Your retailer environment is ready.
        </div>
      ) : null}
      <DashboardOverview />
    </div>
  );
}
