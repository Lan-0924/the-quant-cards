import { Database } from "lucide-react";
import Link from "next/link";

import { Badge, Notice, PageHeader, Panel } from "@/components/ui/primitives";
import type { DatasetSummary } from "@/lib/api/types";
import { backendGet } from "@/lib/server/backend";

import { UniverseSizesChart } from "./universe-sizes-chart";

export const metadata = { title: "Dataset Explorer" };

const METHOD_LABELS: Record<string, string> = {
  ranking: "Ranking",
  adv_window_days: "ADV window (days)",
  min_listing_age_days: "Minimum listing age (days)",
  survivorship: "Survivorship",
  hysteresis: "Hysteresis",
  rebalance: "Rebalancing",
  market: "Market",
};

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <>
      <dt className="text-faint">{label}</dt>
      <dd className="text-fg">{children}</dd>
    </>
  );
}

export default async function DatasetsPage() {
  const res = await backendGet<DatasetSummary>("datasets/qc_binance_usdm_pv_1h", 600);
  if (!res.ok) {
    return (
      <>
        <PageHeader icon={Database} title="Dataset Explorer" />
        <Notice tone="error" title="Dataset information unavailable">
          {res.message}
        </Notice>
      </>
    );
  }
  const d = res.data;
  return (
    <>
      <PageHeader
        icon={Database}
        title="Dataset Explorer"
        subtitle="The data every simulation runs on. Metadata only: prices and features are never exposed."
      />
      {d.synthetic && (
        <div className="mb-3">
          <Notice tone="warn" title="Synthetic data mode">
            This server is running with synthetic test data, not the QuantCard dataset.
          </Notice>
        </div>
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        <Panel title={d.name}>
          <dl className="grid grid-cols-[160px_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
            <Row label="Dataset id">
              <code className="num">{d.id}</code>
            </Row>
            <Row label="Market">{d.market}</Row>
            <Row label="Frequency">
              {d.frequency} bars, {d.timezone}
            </Row>
            <Row label="Bar convention">{d.bar_convention}</Row>
            <Row label="Simulation coverage">
              {d.coverage_start} → {d.coverage_end}
            </Row>
            <Row label="Datafields">
              {d.n_datafields} fields · {d.n_field_aggregations} field/aggregation pairs ·{" "}
              <Link href="/docs#datafields" className="text-accent hover:underline">
                reference
              </Link>
            </Row>
            <Row label="Presets">
              {Object.entries(d.presets).map(([k, p]) => (
                <span key={k} className="mr-3 inline-block">
                  <Badge>{k}</Badge> <span className="num text-muted">{p.start} → {p.end}</span>
                </span>
              ))}
            </Row>
          </dl>
        </Panel>
        <Panel title="Simulation methodology (fixed)">
          <dl className="grid grid-cols-[160px_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
            {Object.entries(d.methodology).map(([k, v]) => (
              <Row key={k} label={k.replaceAll("_", " ")}>
                {String(v)}
              </Row>
            ))}
          </dl>
        </Panel>
      </div>

      <Panel title="Universes" className="mt-3">
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th className="font-medium">Universe</th>
                <th className="text-right font-medium">Entry rank</th>
                <th className="text-right font-medium">Exit rank</th>
                <th className="text-right font-medium">Members / month</th>
                <th className="text-right font-medium">Distinct assets</th>
                <th className="font-medium">Months</th>
              </tr>
            </thead>
            <tbody className="num">
              {d.universes.map((u) => (
                <tr key={u.id}>
                  <td className="font-medium text-fg-strong">{u.id}</td>
                  <td className="text-right">{u.entry_rank}</td>
                  <td className="text-right">{u.exit_rank}</td>
                  <td className="text-right">{u.min_members != null ? `${u.min_members}–${u.max_members}` : "—"}</td>
                  <td className="text-right">{u.symbols_ever ?? "—"}</td>
                  <td className="text-muted">{u.first_month ? `${u.first_month} → ${u.last_month}` : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="mt-3">
          <UniverseSizesChart universes={d.universes} />
        </div>
        <dl className="mt-3 grid grid-cols-[180px_minmax(0,1fr)] gap-x-3 gap-y-1 text-xs">
          {Object.entries(d.universe_method).map(([k, v]) => (
            <Row key={k} label={METHOD_LABELS[k] ?? k}>
              {String(v)}
            </Row>
          ))}
        </dl>
      </Panel>
    </>
  );
}
