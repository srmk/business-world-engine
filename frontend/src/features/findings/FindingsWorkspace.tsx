import { ShieldAlert } from "lucide-react";

import { PlannedFeatureCard } from "@/components/PlannedFeatureCard";

export function FindingsWorkspace() {
  return (
    <PlannedFeatureCard
      title="Deterministic Safety & Financial Risk"
      subtitle="Inspect invariant violations, state diffs, and estimated financial exposure formulas without LLM verdict interference."
      icon={ShieldAlert}
      backendDomain="backend/app/domains/{safety,risk}"
      capabilities={[
        "Evaluate 17+ deterministic invariants covering overselling, margin floors, coupon stacking, and refund/loyalty clawbacks.",
        "Compute Decimal financial exposure estimates with explicit formulas, assumptions, and uncertainty ratings.",
        "Generate Gemini evidence-cited root-cause explanations and trigger isolated 1-click retests.",
      ]}
    />
  );
}
