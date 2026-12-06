import Link from "next/link";
import { ArrowRight, BellRing, BrainCircuit, Check, Globe, KeyRound, Layers, Server, Terminal, UserPlus } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { UsageBar } from "@/components/common/usage-bar";
import { Button } from "@/components/ui/button";
import { UptimeBars } from "@/features/applications/uptime-bars";
import { formatPrice, INCLUDED_IN_EVERY_PLAN, PLANS } from "@/lib/plans";
import { seeded } from "@/lib/random";
import { cn } from "@/lib/utils";
import type { DailyUptime } from "@/types/monitoring";
import { InstallSnippet } from "./install-snippet";
import { LiveSimulator } from "./live-simulator";

export function LandingNav() {
  return (
    <header className="bg-background/80 sticky top-0 z-30 border-b backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 sm:px-6">
        <Link href="/" aria-label="CloudDesk home" className="rounded-lg">
          <Logo />
        </Link>
        <nav aria-label="Sections" className="text-muted-foreground hidden items-center gap-5 text-sm md:flex">
          <a href="#simulator" className="hover:text-foreground transition-colors">Live demo</a>
          <a href="#features" className="hover:text-foreground transition-colors">Features</a>
          <a href="#setup" className="hover:text-foreground transition-colors">Setup</a>
          <a href="#pricing" className="hover:text-foreground transition-colors">Pricing</a>
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <Button asChild variant="ghost" size="sm">
            <Link href="/login">Log In</Link>
          </Button>
          <Button asChild size="sm">
            <Link href="/register">Get Started</Link>
          </Button>
        </div>
      </div>
    </header>
  );
}

export function Hero() {
  return (
    <section className="relative overflow-hidden">
      {/* faint grid + the same soft glow the sign-in page uses */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_top,black,transparent_70%)] opacity-40"
        style={{
          backgroundImage:
            "linear-gradient(var(--border) 1px, transparent 1px), linear-gradient(90deg, var(--border) 1px, transparent 1px)",
          backgroundSize: "44px 44px",
        }}
      />
      <div aria-hidden className="bg-primary/15 pointer-events-none absolute -top-24 left-1/2 h-80 w-[44rem] max-w-full -translate-x-1/2 rounded-full blur-3xl" />

      <div className="relative mx-auto max-w-6xl px-4 pt-16 pb-12 sm:px-6 sm:pt-24">
        <div className="mx-auto max-w-3xl text-center">
          <span className="bg-card/80 text-muted-foreground inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs">
            <BrainCircuit className="text-primary size-3.5" />
            Predictive Insights: anomaly detection and disk forecasts
          </span>
          <h1 className="mt-6 text-4xl font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl">
            Command Your Infrastructure.{" "}
            <span className="from-primary to-chart-2 bg-gradient-to-r bg-clip-text text-transparent">
              Predict Downtime Before It Happens.
            </span>
          </h1>
          <p className="text-muted-foreground mx-auto mt-5 max-w-2xl text-base text-pretty sm:text-lg">
            CloudDesk watches your servers&apos; CPU, memory and disk, checks that your sites stay up, and uses
            anomaly detection to flag unusual behaviour before it turns into an outage. One dashboard, built for
            small teams.
          </p>
          <div className="mt-8 flex flex-col items-stretch justify-center gap-3 sm:flex-row sm:items-center">
            <Button asChild size="lg">
              <Link href="/register">
                Get Started <ArrowRight />
              </Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link href="/login">Log In</Link>
            </Button>
          </div>
          <p className="text-muted-foreground mt-4 text-xs">Push-based agent · No open ports · Runs without root</p>
        </div>

        <div id="simulator" className="mx-auto mt-14 max-w-5xl scroll-mt-24">
          <LiveSimulator />
        </div>
      </div>
    </section>
  );
}

function SectionHeading({ eyebrow, title, children }: { eyebrow: string; title: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-primary text-xs font-medium tracking-wider uppercase">{eyebrow}</p>
      <h2 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">{title}</h2>
      <p className="text-muted-foreground mt-3 text-sm sm:text-base">{children}</p>
    </div>
  );
}

function BentoCard({
  icon: Icon,
  title,
  children,
  visual,
  className,
}: {
  icon: typeof Server;
  title: string;
  children: React.ReactNode;
  visual: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("bg-card hover:border-primary/40 flex flex-col gap-5 rounded-xl border p-5 transition-colors", className)}>
      <div>
        <span className="bg-primary/12 text-primary grid size-9 place-items-center rounded-lg">
          <Icon className="size-4" />
        </span>
        <h3 className="mt-4 font-semibold">{title}</h3>
        <p className="text-muted-foreground mt-1.5 text-sm">{children}</p>
      </div>
      <div className="mt-auto">{visual}</div>
    </div>
  );
}

// Fixed demo numbers for the feature visuals (same on server and browser).
const DEMO_SERVERS = [
  { name: "web-01", cpu: 34, memory: 58, disk: 41 },
  { name: "db-01", cpu: 62, memory: 79, disk: 86 },
  { name: "worker-01", cpu: 21, memory: 46, disk: 33 },
];

function demoUptime(): DailyUptime[] {
  const rand = seeded("landing-uptime");
  return Array.from({ length: 45 }, (_, i) => {
    const r = rand();
    const pct = i === 31 ? 98.7 : r > 0.96 ? 99.6 : 100;
    return { date: `Day ${i + 1}`, uptime_percent: pct, downtime_minutes: Math.round(((100 - pct) / 100) * 1440) };
  });
}

export function FeatureBento() {
  const days = demoUptime();
  return (
    <section id="features" className="mx-auto max-w-6xl scroll-mt-20 px-4 py-20 sm:px-6">
      <SectionHeading eyebrow="Modules" title="Everything you need to keep things running">
        The same pages you get after signing up: servers, uptime checks, alerts and analytics in one place.
      </SectionHeading>

      <div className="mt-12 grid gap-4 lg:grid-cols-3">
        <BentoCard
          icon={Server}
          title="Servers"
          className="lg:col-span-2"
          visual={
            <div className="bg-background/50 divide-y rounded-lg border text-xs">
              <div className="text-muted-foreground grid grid-cols-[5.5rem_repeat(3,minmax(0,1fr))] sm:grid-cols-[1fr_repeat(3,minmax(0,1fr))] gap-3 px-3 py-2 text-[11px] font-medium">
                <span>Host</span><span>CPU</span><span>Memory</span><span>Disk</span>
              </div>
              {DEMO_SERVERS.map((s) => (
                <div key={s.name} className="grid grid-cols-[5.5rem_repeat(3,minmax(0,1fr))] sm:grid-cols-[1fr_repeat(3,minmax(0,1fr))] items-center gap-3 px-3 py-2.5">
                  <span className="truncate font-mono font-medium">{s.name}</span>
                  <UsageBar value={s.cpu} barClassName="flex-1 min-w-6" />
                  <UsageBar value={s.memory} barClassName="flex-1 min-w-6" />
                  <UsageBar value={s.disk} barClassName="flex-1 min-w-6" />
                </div>
              ))}
            </div>
          }
        >
          A lightweight Python agent reports CPU, memory, disk and network every 30 seconds. Bars turn amber at
          75% and red at 90%, and each server gets its own history charts.
        </BentoCard>

        <BentoCard
          icon={Globe}
          title="Uptime"
          visual={
            <div>
              <div className="mb-2 flex items-baseline justify-between text-xs">
                <span className="text-muted-foreground">api.example.com</span>
                <span className="text-ok font-medium tabular-nums">99.97%</span>
              </div>
              <UptimeBars days={days} />
              <div className="text-muted-foreground mt-1.5 flex justify-between text-[11px]">
                <span>45 days ago</span><span>Today</span>
              </div>
            </div>
          }
        >
          HTTP checks on your sites and APIs, with response times, daily uptime bars and an outage history.
        </BentoCard>

        <BentoCard
          icon={BellRing}
          title="Smart Alerts"
          visual={
            <div className="flex items-center gap-3">
              <div className="relative h-16 flex-1">
                {[0, 1, 2, 3].map((i) => (
                  <div
                    key={i}
                    aria-hidden={i < 3}
                    className="bg-secondary absolute inset-x-0 flex h-9 items-center gap-2 rounded-md border px-2.5 text-[11px] shadow-sm"
                    style={{ top: i * 7, transform: `scale(${1 - (3 - i) * 0.05})`, opacity: 0.45 + i * 0.18 }}
                  >
                    {i === 3 && (
                      <>
                        <span className="bg-bad size-1.5 shrink-0 rounded-full" />
                        <span className="truncate font-mono">memory &gt; 90% db-01</span>
                        <span className="text-muted-foreground ml-auto shrink-0">+13</span>
                      </>
                    )}
                  </div>
                ))}
              </div>
              <ArrowRight className="text-muted-foreground size-4 shrink-0" />
              <div className="border-warn/40 bg-warn/10 rounded-md border px-3 py-2 text-center">
                <p className="text-warn text-lg leading-none font-semibold">1</p>
                <p className="text-muted-foreground mt-1 text-[10px]">incident</p>
              </div>
            </div>
          }
        >
          Rules for CPU, memory, disk, offline servers, downtime and slow responses. Related alerts that fire together are grouped, so a
          noisy outage pages you once.
        </BentoCard>

        <BentoCard
          icon={BrainCircuit}
          title="AI Analytics"
          className="lg:col-span-2"
          visual={<ForecastSparkline />}
        >
          Predictive Insights learns each server&apos;s normal behaviour and flags outliers with Z-score and
          Isolation Forest anomaly detection. It also forecasts when a disk will fill up, so you can act days ahead.
        </BentoCard>
      </div>
    </section>
  );
}

// Disk usage so far (solid), the forecast (dashed) and the 90% line it will cross.
function ForecastSparkline() {
  const past = [52, 54, 55, 57, 58, 61, 62, 64, 66, 67];
  const future = [67, 70, 73, 76, 79, 82, 85, 88, 91];
  const w = 600;
  const h = 110;
  const n = past.length + future.length - 1;
  const x = (i: number) => (i / (n - 1)) * w;
  const y = (v: number) => h - ((v - 40) / 60) * h;
  const line = (vals: number[], offset: number) => vals.map((v, i) => `${i ? "L" : "M"}${x(i + offset).toFixed(1)},${y(v).toFixed(1)}`).join(" ");

  return (
    <div className="bg-background/50 rounded-lg border p-3">
      <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px]">
        <span className="font-mono font-medium">db-01 · /var/lib/postgresql</span>
        <span className="text-muted-foreground flex items-center gap-1.5"><span className="bg-chart-1 h-0.5 w-3 rounded" />Disk used</span>
        <span className="text-muted-foreground flex items-center gap-1.5"><span className="border-chart-2 w-3 border-t-2 border-dashed" />Forecast</span>
        <span className="text-warn ml-auto font-medium">Reaches 90% in ~8 days</span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="h-24 w-full" preserveAspectRatio="none" role="img" aria-label="Disk usage rising from 52% to 67%, forecast to cross 90% in about 8 days">
        <defs>
          <linearGradient id="landing-forecast-fill" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.25} />
            <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <line x1={0} x2={w} y1={y(90)} y2={y(90)} stroke="var(--bad)" strokeOpacity={0.6} strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />
        <path d={`${line(past, 0)} L${x(past.length - 1)},${h} L0,${h} Z`} fill="url(#landing-forecast-fill)" />
        <path d={line(past, 0)} fill="none" stroke="var(--chart-1)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
        <path d={line(future, past.length - 1)} fill="none" stroke="var(--chart-2)" strokeWidth={2} strokeDasharray="6 5" vectorEffect="non-scaling-stroke" />
      </svg>
    </div>
  );
}

const STEPS = [
  { icon: UserPlus, title: "Create your account", text: "Sign up with your name and work email. It takes under a minute." },
  { icon: KeyRound, title: "Add a server", text: "Give it a name and CloudDesk shows a one-time agent key for it." },
  { icon: Terminal, title: "Run the agent", text: "One command on the server. Data shows up on your dashboard within a minute." },
];

export function SetupSteps() {
  return (
    <section id="setup" className="border-y bg-sidebar/60 scroll-mt-16">
      <div className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
        <SectionHeading eyebrow="Setup" title="Monitoring in three steps">
          No SSH keys to hand over and no firewall changes. The agent only makes outgoing HTTPS calls.
        </SectionHeading>

        <div className="mt-12 grid items-start gap-8 lg:grid-cols-5">
          <ol className="space-y-3 lg:col-span-2">
            {STEPS.map(({ icon: Icon, title, text }, i) => (
              <li key={title} className="bg-card flex gap-4 rounded-xl border p-4">
                <span className="bg-primary/12 text-primary grid size-9 shrink-0 place-items-center rounded-lg text-sm font-semibold">
                  {i + 1}
                </span>
                <div>
                  <p className="flex items-center gap-2 font-medium">
                    {title} <Icon className="text-muted-foreground size-3.5" />
                  </p>
                  <p className="text-muted-foreground mt-1 text-sm">{text}</p>
                </div>
              </li>
            ))}
          </ol>

          <div className="space-y-4 lg:col-span-3">
            <InstallSnippet />
            <ul className="text-muted-foreground grid gap-2 text-sm sm:grid-cols-2">
              <li className="flex gap-2"><Layers className="text-primary mt-0.5 size-4 shrink-0" />Sends CPU, memory, disk and network every 30 s</li>
              <li className="flex gap-2"><Layers className="text-primary mt-0.5 size-4 shrink-0" />Keeps data in a buffer if your network drops</li>
              <li className="flex gap-2"><Layers className="text-primary mt-0.5 size-4 shrink-0" />Never reads processes, users or file contents</li>
              <li className="flex gap-2"><Layers className="text-primary mt-0.5 size-4 shrink-0" />systemd setup included for production</li>
            </ul>
          </div>
        </div>
      </div>
    </section>
  );
}

export function Pricing() {
  return (
    <section id="pricing" className="mx-auto max-w-6xl scroll-mt-20 px-4 pt-20 sm:px-6">
      <SectionHeading eyebrow="Pricing" title="Free for your first 3 servers">
        Start free with no card. When you need to watch more servers, pick a paid plan. Every feature is on
        every plan; you only pay for more servers.
      </SectionHeading>

      <div className="mt-12 grid gap-4 md:grid-cols-3">
        {PLANS.map((plan) => {
          const featured = plan.id === "pro";
          return (
            <div
              key={plan.id}
              className={cn(
                "bg-card relative flex flex-col rounded-xl border p-6",
                featured && "border-primary shadow-[0_0_0_1px_var(--primary)]",
              )}
            >
              {featured && (
                <span className="bg-primary text-primary-foreground absolute -top-3 left-6 rounded-full px-2.5 py-0.5 text-xs font-medium">
                  Most popular
                </span>
              )}
              <h3 className="font-semibold">{plan.name}</h3>
              <p className="text-muted-foreground mt-1 text-sm">{plan.description}</p>
              <p className="mt-5">
                <span className="text-4xl font-semibold tracking-tight tabular-nums">{formatPrice(plan)}</span>
                <span className="text-muted-foreground text-sm"> / month</span>
              </p>
              <p className="mt-1 text-sm font-medium">Up to {plan.max_servers} servers</p>
              <ul className="text-muted-foreground mt-5 space-y-2 text-sm">
                {INCLUDED_IN_EVERY_PLAN.map((item) => (
                  <li key={item} className="flex gap-2">
                    <Check className="text-primary mt-0.5 size-4 shrink-0" />
                    {item}
                  </li>
                ))}
              </ul>
              <Button asChild className="mt-6" variant={featured ? "default" : "outline"}>
                <Link href="/register">{plan.price_per_month === 0 ? "Start for free" : `Get ${plan.name}`}</Link>
              </Button>
            </div>
          );
        })}
      </div>
      <p className="text-muted-foreground mt-6 text-center text-xs">
        Prices in US dollars. Everyone starts on Free; upgrade any time from Settings.
      </p>
    </section>
  );
}

export function FinalCta() {
  return (
    <section className="mx-auto max-w-6xl px-4 py-20 sm:px-6">
      <div className="bg-card relative overflow-hidden rounded-2xl border px-6 py-12 text-center sm:px-12">
        <div aria-hidden className="bg-primary/15 pointer-events-none absolute -bottom-24 left-1/2 h-56 w-[36rem] max-w-full -translate-x-1/2 rounded-full blur-3xl" />
        <h2 className="relative text-2xl font-semibold tracking-tight sm:text-3xl">See your own servers in CloudDesk</h2>
        <p className="text-muted-foreground relative mx-auto mt-3 max-w-xl text-sm sm:text-base">
          Create an account, add a server and watch the first metrics arrive.
        </p>
        <div className="relative mt-7 flex flex-col items-stretch justify-center gap-3 sm:flex-row sm:items-center">
          <Button asChild size="lg">
            <Link href="/register">Get Started <ArrowRight /></Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link href="/login">Log In</Link>
          </Button>
        </div>
      </div>
    </section>
  );
}

export function LandingFooter() {
  return (
    <footer className="border-t">
      <div className="text-muted-foreground mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 py-8 text-xs sm:flex-row sm:px-6">
        <Logo />
        <p>Monitoring for small teams</p>
        <div className="flex gap-4">
          <Link href="/login" className="hover:text-foreground">Log In</Link>
          <Link href="/register" className="hover:text-foreground">Get Started</Link>
        </div>
      </div>
    </footer>
  );
}
