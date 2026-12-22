"use client";

import { Database } from "lucide-react";

import { Input, Label, SegmentedControl } from "@/components/ui/primitives";
import type { DatasetSummary } from "@/lib/api/types";
import { DEFAULT_COVERAGE, DEFAULT_PRESETS, presetFor, type SettingsErrors, type SettingsForm, UNIVERSES } from "@/lib/simulation/settings";

const PRESET_LABELS: Record<string, string> = { train: "Train", test: "Test", full: "Full" };

function FieldError({ children }: { children?: string }) {
  return children ? <p className="mt-1 text-2xs text-neg">{children}</p> : null;
}

export function SimulationSettingsForm({
  value,
  onChange,
  errors,
  dataset,
  disabled,
}: {
  value: SettingsForm;
  onChange: (v: SettingsForm) => void;
  errors: SettingsErrors;
  dataset?: DatasetSummary;
  disabled?: boolean;
}) {
  const presets = dataset?.presets ?? DEFAULT_PRESETS;
  const coverage = dataset ? { start: dataset.coverage_start, end: dataset.coverage_end } : DEFAULT_COVERAGE;
  const active = presetFor(value, presets);
  const sizes = Object.fromEntries((dataset?.universes ?? []).map((u) => [u.id, u]));

  const toggle = (u: string) =>
    onChange({ ...value, universes: value.universes.includes(u) ? value.universes.filter((x) => x !== u) : [...value.universes, u] });

  return (
    <fieldset disabled={disabled} className="space-y-4">
      <div className="flex items-center gap-2 rounded-md border border-line bg-panel-2/60 px-2.5 py-2 text-xs text-muted">
        <Database className="size-3.5 shrink-0 text-faint" aria-hidden />
        <span className="truncate">{dataset?.name ?? "QuantCard Binance USDT-M price/volume, hourly"}</span>
      </div>

      <div>
        <Label>Universes</Label>
        <SegmentedControl
          ariaLabel="Universes"
          className="grid w-full grid-cols-4"
          options={UNIVERSES.map((u) => ({
            value: u,
            label: u,
            title: sizes[u] ? `Top ${u.slice(1)} by 30-day dollar volume · entry rank ${sizes[u].entry_rank}, exit rank ${sizes[u].exit_rank}` : undefined,
          }))}
          value={value.universes}
          onToggle={toggle}
          disabled={disabled}
        />
        <p className="mt-1.5 text-2xs text-faint">Pick several to run one simulation per universe, as a batch.</p>
        <FieldError>{errors.universes}</FieldError>
      </div>

      <div>
        <div className="mb-1.5 flex items-center justify-between">
          <Label className="mb-0">Period (UTC, inclusive)</Label>
          <SegmentedControl
            size="sm"
            ariaLabel="Period presets"
            options={Object.entries(presets).map(([name, p]) => ({ value: name, label: PRESET_LABELS[name] ?? name, title: `${p.start} → ${p.end}` }))}
            value={active ?? ""}
            onToggle={(name) => onChange({ ...value, start: presets[name].start, end: presets[name].end })}
            disabled={disabled}
          />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div>
            <Input
              type="date"
              aria-label="Start date"
              min={coverage.start}
              max={coverage.end}
              value={value.start}
              onChange={(e) => onChange({ ...value, start: e.target.value })}
              className="num"
            />
            <FieldError>{errors.start}</FieldError>
          </div>
          <div>
            <Input
              type="date"
              aria-label="End date"
              min={coverage.start}
              max={coverage.end}
              value={value.end}
              onChange={(e) => onChange({ ...value, end: e.target.value })}
              className="num"
            />
            <FieldError>{errors.end}</FieldError>
          </div>
        </div>
        <FieldError>{errors.period}</FieldError>
        <p className="mt-1.5 text-2xs text-faint">
          Data covers {coverage.start} → {coverage.end}. Train is in-sample; keep Test for out-of-sample checks.
        </p>
      </div>

      <div>
        <Label htmlFor="cost-bps">Transaction cost (bps, round trip)</Label>
        <div className="flex items-center gap-2">
          <Input
            id="cost-bps"
            inputMode="decimal"
            value={value.cost_bps}
            onChange={(e) => onChange({ ...value, cost_bps: e.target.value })}
            className="num w-24"
          />
          <SegmentedControl
            size="sm"
            ariaLabel="Cost presets"
            options={["0", "2", "6", "10"].map((c) => ({ value: c, label: `${c}` }))}
            value={value.cost_bps.trim()}
            onToggle={(c) => onChange({ ...value, cost_bps: c })}
            disabled={disabled}
          />
        </div>
        <FieldError>{errors.cost_bps}</FieldError>
      </div>

      <dl className="grid grid-cols-2 gap-x-3 gap-y-1 rounded-md border border-line bg-panel-2/60 px-2.5 py-2 text-2xs">
        <dt className="text-faint">Frequency</dt>
        <dd className="text-muted">1 hour</dd>
        <dt className="text-faint">Execution lag</dt>
        <dd className="text-muted">1 bar</dd>
        <dt className="text-faint">Positions</dt>
        <dd className="text-muted">demeaned, unit gross</dd>
        <dt className="text-faint">Min. assets per bar</dt>
        <dd className="text-muted">3</dd>
      </dl>
    </fieldset>
  );
}
