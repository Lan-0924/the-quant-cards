"use client";

import { Badge, Notice, Spinner } from "@/components/ui/primitives";
import { describeError } from "@/lib/api/client";
import type { ValidationOut } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const SEVERITY_STYLE = {
  error: "text-neg",
  warning: "text-warn",
  info: "text-accent",
} as const;

export function ValidationPanel({
  expression,
  result,
  fetching,
  error,
}: {
  expression: string;
  result: ValidationOut | undefined;
  fetching: boolean;
  error: unknown;
}) {
  if (!expression.trim()) {
    return <p className="text-xs text-muted">Write an expression, e.g. rank(close). Press Ctrl+Space for suggestions.</p>;
  }
  if (error) return <Notice tone="error" title="Validation unavailable">{describeError(error)}</Notice>;
  if (!result) return <Spinner />;

  return (
    <div className="space-y-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        {result.valid ? <Badge tone="pos">Valid</Badge> : <Badge tone="neg">Invalid</Badge>}
        {fetching && <Spinner />}
        {result.valid && (
          <span className="num text-2xs text-muted">
            id {result.alpha_id} · depth {result.depth} · {result.node_count} nodes · lookback {result.lookback} bars
          </span>
        )}
      </div>
      {result.diagnostics.length > 0 && (
        <ul className="space-y-1" aria-label="Diagnostics">
          {result.diagnostics.map((d, i) => (
            <li key={i} className="flex gap-2">
              <span className={cn("w-14 shrink-0 text-2xs font-semibold uppercase", SEVERITY_STYLE[d.severity])}>{d.severity}</span>
              <span className="min-w-0">
                {d.message}
                {d.span && (
                  <span className="num ml-1 text-2xs text-faint">
                    [{d.span[0]}–{d.span[1]}]
                  </span>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
      {result.valid && result.canonical && (
        <div>
          <div className="mb-0.5 text-2xs tracking-wider text-muted uppercase">Canonical form</div>
          <pre className="surface-dark num overflow-x-auto rounded-md bg-bg px-2.5 py-2 text-xs whitespace-pre-wrap text-fg-strong">
            {result.canonical}
          </pre>
          <div className="mt-1 text-2xs text-muted">
            Uses {result.datafields.map((f) => <code key={f} className="num mr-1 text-fg">{f}</code>)}
          </div>
        </div>
      )}
    </div>
  );
}
