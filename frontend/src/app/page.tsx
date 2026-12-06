import type { Metadata } from "next";
import { FeatureBento, FinalCta, Hero, LandingFooter, LandingNav, SetupSteps } from "@/features/landing/landing-sections";

export const metadata: Metadata = {
  title: "CloudDesk · Command your infrastructure",
  description:
    "Server monitoring, uptime checks and anomaly detection for small teams. Predict downtime before it happens.",
};

// The public welcome page. It is open to everyone (see PUBLIC_EXACT in proxy.ts)
// and uses only local demo data: no API calls.
export default function Home() {
  return (
    <div className="min-h-screen">
      <LandingNav />
      <main>
        <Hero />
        <FeatureBento />
        <SetupSteps />
        <FinalCta />
      </main>
      <LandingFooter />
    </div>
  );
}
