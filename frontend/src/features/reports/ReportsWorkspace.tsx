import { FileCheck2 } from "lucide-react";

import { PlannedFeatureCard } from "@/components/PlannedFeatureCard";

export function ReportsWorkspace() {
  return (
    <PlannedFeatureCard
      title="Launch Verdict & Evidence Reports"
      subtitle="Deterministic LAUNCH BLOCKED, READY, or INCONCLUSIVE pre-launch gates with exportable audit evidence."
      icon={FileCheck2}
      backendDomain="backend/app/domains/{verdict,reporting}"
      capabilities={[
        "Compute deterministic LAUNCH BLOCKED / READY / INCONCLUSIVE verdicts strictly from verified checks and coverage.",
        "Assemble immutable multi-section evidence reports with trace IDs, snapshot hashes, and exposure bounds.",
        "Export verification reports to PDF and CSV for release sign-off.",
      ]}
    />
  );
}
