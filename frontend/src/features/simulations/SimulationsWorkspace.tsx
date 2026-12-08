import { FlaskConical } from "lucide-react";

import { PlannedFeatureCard } from "@/components/PlannedFeatureCard";

export function SimulationsWorkspace() {
  return (
    <PlannedFeatureCard
      title="AsyncIO Simulation Console"
      subtitle="Run concurrent omnichannel shopper simulations against the isolated Digital Twin with WebSocket live telemetry."
      icon={FlaskConical}
      backendDomain="backend/app/domains/simulation + backend/app/events"
      capabilities={[
        "Launch bounded AsyncIO simulation runs across web, mobile app, and physical store POS channels.",
        "Trigger concurrency race barriers on last-unit SKUs and single-use coupons.",
        "Stream real-time step decisions, stock transitions, and invariant alerts over WebSockets.",
      ]}
    />
  );
}
