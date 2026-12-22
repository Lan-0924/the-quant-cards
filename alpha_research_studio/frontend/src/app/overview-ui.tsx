import { ArrowUpRight } from "lucide-react";
import Link from "next/link";

import { ExprText } from "@/components/ui/expr-text";
import { EXAMPLES, editorHref } from "@/lib/examples";
import { cn } from "@/lib/utils";

/*
 * Overview page building blocks. Sections are separated by hairlines and typography rather than
 * boxed cards; the accent colour is kept for state, not decoration.
 */

/** Section title row: name, a quiet description, and an optional link on the right. */
export function SectionHeader({
  title,
  meta,
  action,
  className,
}: {
  title: string;
  meta?: React.ReactNode;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex items-end justify-between gap-4 border-b border-line/70 pb-2.5", className)}>
      <div className="min-w-0">
        <h2 className="text-[13px] font-semibold tracking-[-0.005em] text-fg-strong">{title}</h2>
        {meta && <p className="mt-0.5 truncate text-xs text-faint">{meta}</p>}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

/** Understated navigation link ("History ↗"). */
export function TextLink({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link href={href} className="group inline-flex items-center gap-0.5 text-xs text-muted transition-colors hover:text-accent-strong">
      {children}
      <ArrowUpRight className="size-3.5 text-faint transition-colors group-hover:text-accent-strong" aria-hidden />
    </Link>
  );
}

/** Small-caps label used above numbers and table columns. */
export const LABEL = "text-[10.5px] font-medium tracking-[0.08em] text-faint uppercase";

export { ExprText };

/** Numbered, editorial index of the starter alphas; each entry opens in the workspace. */
export function ExampleLibrary() {
  return (
    <section aria-labelledby="examples-title">
      <div className="flex items-end justify-between gap-4 border-b border-line/70 pb-2.5">
        <div>
          <h2 id="examples-title" className="text-[13px] font-semibold text-fg-strong">
            Example library
          </h2>
          <p className="mt-0.5 text-xs text-faint">Starting points with a one-line rationale. Each opens in the workspace, ready to edit and run.</p>
        </div>
        <TextLink href="/docs/language">Language guide</TextLink>
      </div>
      <ol className="mt-3 grid rounded-lg bg-panel px-5 shadow-card lg:grid-cols-2 lg:gap-x-10">
        {EXAMPLES.map((e, i) => (
          <li key={e.name} className="border-b border-line/70 last:border-b-0 lg:[&:nth-last-child(2)]:border-b-0">
            <Link href={editorHref(e.expression)} className="group -mx-3 grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 rounded-sm px-3 py-4 transition-colors hover:bg-panel-2">
              <span className="pt-px font-mono text-xs text-warn/85 tabular-nums">{String(i + 1).padStart(2, "0")}</span>
              <span className="min-w-0">
                <span className="flex items-baseline justify-between gap-3">
                  <span className="text-sm font-medium text-fg-strong">{e.name}</span>
                  <span className="flex shrink-0 items-center gap-0.5 text-xs text-faint transition-colors group-hover:text-accent-strong">
                    Open
                    <ArrowUpRight className="size-3.5" aria-hidden />
                  </span>
                </span>
                <span className="mt-1 block text-[13px] leading-snug text-muted">{e.idea}</span>
                <ExprText expression={e.expression} className="mt-2.5 block truncate" />
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </section>
  );
}
