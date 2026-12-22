import { BookText } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader, Panel } from "@/components/ui/primitives";

export const metadata: Metadata = { title: "Expression language" };

const EXAMPLES: [string, string][] = [
  ["rank(close)", "Cross-sectional rank of the hourly close (a bare datafield means :last)."],
  ["neg(ts_return(close:last, window=24))", "24-hour reversal: short recent winners, long recent losers."],
  ["sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))", "Upper-wick pressure minus the demeaned candle body."],
  ["ts_corr(rank(log_return:sum), rank(quote_volume:sum), window=48)", "48-hour correlation between return rank and volume rank."],
  ["where(greater(volume:sum, ts_mean(volume:sum, window=24)), neg(log_return:sum), 0)", "Reversal only in hours with above-average volume."],
  ["winsorize(log_return:sum, lower_q=0.05, upper_q=0.95)", "Hourly log return with cross-sectional tails clipped."],
];

export default function LanguagePage() {
  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-2 text-xs">
        <Link href="/docs" className="text-muted hover:text-fg">
          Documentation
        </Link>
        <span className="text-faint"> / expression language</span>
      </div>
      <PageHeader
        icon={BookText}
        title="Expression language"
        subtitle="One expression produces a number for every asset and every hour; the simulator turns it into portfolio weights."
      />
      <div className="prose-studio space-y-3 text-xs">
        <Panel title="Building blocks">
          <table className="data-table">
            <tbody>
              <tr>
                <th>Datafield</th>
                <td>
                  <code>close</code>, <code>volume:sum</code>, <code>order_imbalance:mean</code>. A datafield is an hourly matrix (assets ×
                  hours) built from 5-minute Binance klines. The part after <code>:</code> says how the twelve 5-minute values of each hour
                  are combined; a bare name means <code>:last</code>. See{" "}
                  <Link className="text-accent hover:underline" href="/docs?tab=datafields">
                    datafields
                  </Link>
                  .
                </td>
              </tr>
              <tr>
                <th>Operator</th>
                <td>
                  <code>rank(x)</code>, <code>ts_mean(x, window=24)</code>, <code>add(x, y)</code>. Inputs first, then named parameters.
                  Every operator acts across assets (cross-sectional), along each asset&apos;s own history (time-series) or element-wise.
                  See{" "}
                  <Link className="text-accent hover:underline" href="/docs">
                    operators
                  </Link>
                  .
                </td>
              </tr>
              <tr>
                <th>Number</th>
                <td>
                  <code>2</code>, <code>-0.5</code>, <code>1e-3</code>. As an input, a number is the same value for every asset and hour. Up
                  to 6 significant digits.
                </td>
              </tr>
            </tbody>
          </table>
        </Panel>

        <Panel title="Rules">
          <ul>
            <li>
              Functional syntax only: write <code>add(a, b)</code>, not <code>a + b</code>; <code>greater(a, b)</code>, not{" "}
              <code>a &gt; b</code>; <code>neg(x)</code>, not <code>-x</code> (a minus sign is allowed only in front of a number).
            </li>
            <li>
              Parameters are named: <code>ts_mean(close, window=24)</code>. <code>window</code> and <code>min_periods</code> are whole
              numbers of hourly bars.
            </li>
            <li>
              Time-series windows look back only: <code>window=24</code> uses the current hour and the 23 before it. No operator can see
              the future.
            </li>
            <li>
              Assets outside the selected universe at a given hour are <em>missing</em> and are ignored by cross-sectional operators;
              missing values are never replaced by zero.
            </li>
            <li>
              Limits: 2000 characters, depth 10, 64 nodes, windows up to 5000 bars. At least one datafield is required.
            </li>
          </ul>
        </Panel>

        <Panel title="Canonical form and alpha id">
          <p>
            Every valid expression is rewritten in a canonical form (<code>close</code> → <code>close:last</code>, one space after
            commas, <code>exponent=2</code> → <code>exponent=2.0</code>). The canonical text is the alpha&apos;s identity; its id is the
            first 16 hex digits of its SHA-256, exactly as in the QuantCard research system.
          </p>
        </Panel>

        <Panel title="Examples">
          <ul className="!list-none !pl-0">
            {EXAMPLES.map(([e, why]) => (
              <li key={e} className="mb-2">
                <Link href={`/editor?expr=${encodeURIComponent(e)}`} className="num text-accent hover:underline">
                  {e}
                </Link>
                <div className="text-muted">{why}</div>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}
