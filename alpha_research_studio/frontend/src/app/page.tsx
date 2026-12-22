import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import { auth } from "@/auth";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

import { DatasetGlance } from "./dataset-glance";
import { ExampleLibrary, LABEL } from "./overview-ui";
import { RecentActivity } from "./recent-activity";

const STEPS = [
  {
    title: "Write",
    text: "Compose an expression from cross-sectional and time-series operators over hourly datafields, with autocomplete, inline docs and live validation.",
  },
  {
    title: "Simulate",
    text: "Backtest on point-in-time U20–U100 universes with costs, a one-bar execution lag and no look-ahead.",
  },
  {
    title: "Compare",
    text: "Read Sharpe, turnover, fitness and drawdown, then compare universes, versions and ideas side by side.",
  },
];

function todayUtc(): string {
  return new Date().toLocaleDateString("en-GB", { timeZone: "UTC", weekday: "short", day: "2-digit", month: "short", year: "numeric" });
}

export default async function OverviewPage() {
  const session = await auth();
  const signedIn = Boolean(session?.user?.studioSub);
  const firstName = session?.user?.name?.split(" ")[0];

  if (signedIn) {
    return (
      <div className="space-y-12 pt-3 pb-6">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className={LABEL}>{todayUtc()} · UTC</p>
            <h1 className="mt-2 text-2xl font-semibold tracking-[-0.02em] text-fg-strong">{firstName ? `Welcome back, ${firstName}` : "Welcome back"}</h1>
          </div>
          <div className="flex items-center gap-1">
            <Button asChild variant="ghost" className="rounded-sm text-[13px]">
              <Link href="/docs">Documentation</Link>
            </Button>
            <Button asChild variant="primary" className="rounded-sm text-[13px]">
              <Link href="/editor">Open workspace</Link>
            </Button>
          </div>
        </header>
        <RecentActivity />
        <ExampleLibrary />
      </div>
    );
  }

  return (
    <div className="space-y-14 pt-6 pb-6">
      <section className="max-w-3xl">
        <p className={cn(LABEL, "text-warn/90")}>Binance USDT-M perpetuals · hourly bars · 2021–2026</p>
        <h1 className="mt-5 text-4xl leading-[1.08] font-semibold tracking-[-0.03em] text-fg-strong sm:text-[44px]">
          Research crypto alphas,
          <br />
          <span className="text-muted">from idea to equity curve.</span>
        </h1>
        <p className="mt-6 max-w-xl text-[15px] leading-relaxed text-muted">
          Write formulaic alpha expressions, simulate them on QuantCard&apos;s point-in-time universes and read the results in seconds. Free to
          explore; sign in with Google to run simulations and keep a private library.
        </p>
        <div className="mt-8 flex flex-wrap items-center gap-5">
          <Button asChild variant="primary" size="lg" className="rounded-sm">
            <Link href="/editor">Open the workspace</Link>
          </Button>
          <Link href="/signin" className="group inline-flex items-center gap-1 text-sm text-muted transition-colors hover:text-accent-strong">
            Sign in with Google
            <ArrowUpRight className="size-4 text-faint group-hover:text-accent-strong" aria-hidden />
          </Link>
        </div>
      </section>

      <ol className="grid rounded-lg bg-panel px-6 shadow-card md:grid-cols-3 md:divide-x md:divide-line/70">
        {STEPS.map((s, i) => (
          <li key={s.title} className="py-6 md:px-6 md:first:pl-0 md:last:pr-0">
            <div className="flex items-baseline gap-3">
              <span className="font-mono text-xs text-warn/85 tabular-nums">{String(i + 1).padStart(2, "0")}</span>
              <h2 className="text-sm font-semibold text-fg-strong">{s.title}</h2>
            </div>
            <p className="mt-2 pl-8 text-[13px] leading-relaxed text-muted">{s.text}</p>
          </li>
        ))}
      </ol>

      <ExampleLibrary />

      <DatasetGlance />
    </div>
  );
}
