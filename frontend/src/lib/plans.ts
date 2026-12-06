import type { Plan } from "@/types/monitoring";

// The plans on offer. The backend's list (backend/app/modules/billing/plans.py)
// is the one that is enforced; this copy is for the public landing page, which
// shows prices without calling the API. Keep the two in step.
export const PLANS: Plan[] = [
  { id: "free", name: "Free", price_per_month: 0, max_servers: 3, description: "For side projects and trying CloudDesk out." },
  { id: "pro", name: "Pro", price_per_month: 19, max_servers: 25, description: "For small teams running production workloads." },
  { id: "business", name: "Business", price_per_month: 79, max_servers: 100, description: "For growing fleets that need room to scale." },
];

// Everything else is the same on every plan.
export const INCLUDED_IN_EVERY_PLAN = [
  "Uptime checks for your sites and APIs",
  "Smart alerts and incident grouping",
  "Predictive insights and disk forecasts",
  "Email alerts and unlimited team members",
];

export const formatPrice = (p: Plan) => `$${p.price_per_month}`;
