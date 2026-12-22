import { AlertTriangle, CircleAlert, Info, Loader2, type LucideIcon } from "lucide-react";
import * as React from "react";

import { cn } from "@/lib/utils";

/** Card with an optional title bar. `Panel` is kept as the name used across the app. */
export function Panel({
  title,
  icon: Icon,
  description,
  actions,
  className,
  bodyClassName,
  children,
}: {
  title?: React.ReactNode;
  icon?: LucideIcon;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={cn("rounded-lg border border-line bg-panel shadow-card", className)}>
      {(title || actions) && (
        <header className="flex min-h-10 items-center justify-between gap-2 border-b border-line px-3.5 py-1.5">
          <div className="flex min-w-0 items-center gap-2">
            {Icon && <Icon className="size-4 shrink-0 text-faint" aria-hidden />}
            <div className="min-w-0">
              <h2 className="truncate text-xs font-semibold text-fg-strong">{title}</h2>
              {description && <p className="truncate text-2xs text-muted">{description}</p>}
            </div>
          </div>
          {actions && <div className="flex shrink-0 items-center gap-1">{actions}</div>}
        </header>
      )}
      <div className={cn("p-3.5", bodyClassName)}>{children}</div>
    </section>
  );
}

export const Card = Panel;

const FIELD =
  "w-full rounded-md border border-line-strong bg-panel text-xs text-fg placeholder:text-faint transition-colors hover:border-faint/50 focus:border-accent focus:outline-none focus-visible:outline-none focus:ring-2 focus:ring-accent/25 disabled:opacity-50";

export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(
  ({ className, ...props }, ref) => <input ref={ref} className={cn(FIELD, "h-8 px-2.5", className)} {...props} />,
);
Input.displayName = "Input";

export const Textarea = React.forwardRef<HTMLTextAreaElement, React.TextareaHTMLAttributes<HTMLTextAreaElement>>(
  ({ className, ...props }, ref) => <textarea ref={ref} className={cn(FIELD, "px-2.5 py-2", className)} {...props} />,
);
Textarea.displayName = "Textarea";

export function Label({ children, htmlFor, className }: { children: React.ReactNode; htmlFor?: string; className?: string }) {
  return (
    <label htmlFor={htmlFor} className={cn("mb-1.5 block text-2xs font-medium text-muted", className)}>
      {children}
    </label>
  );
}

const BADGE_TONES = {
  neutral: "border-line-strong bg-panel-2 text-muted",
  accent: "border-accent/30 bg-accent/10 text-accent-strong",
  pos: "border-pos/30 bg-pos/10 text-pos",
  neg: "border-neg/30 bg-neg/10 text-neg",
  warn: "border-warn/30 bg-warn/10 text-warn",
  lavender: "border-lavender/30 bg-lavender/10 text-lavender",
} as const;

export type BadgeTone = keyof typeof BADGE_TONES;

export function Badge({
  tone = "neutral",
  children,
  className,
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex h-5 items-center gap-1 whitespace-nowrap rounded-full border px-2 text-2xs font-medium [&_svg]:size-3",
        BADGE_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

export function Notice({
  tone = "neutral",
  title,
  children,
  className,
}: {
  tone?: "neutral" | "error" | "warn";
  title?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const tones = {
    neutral: { box: "border-line-strong bg-panel-2", title: "text-fg-strong", Icon: Info, icon: "text-accent" },
    error: { box: "border-neg/35 bg-neg/[0.06]", title: "text-neg", Icon: CircleAlert, icon: "text-neg" },
    warn: { box: "border-warn/35 bg-warn/[0.06]", title: "text-warn", Icon: AlertTriangle, icon: "text-warn" },
  }[tone];
  const { Icon } = tones;
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cn("flex gap-2.5 rounded-md border px-3 py-2.5 text-xs", tones.box, className)}>
      <Icon className={cn("mt-px size-4 shrink-0", tones.icon)} aria-hidden />
      <div className="min-w-0">
        {title && <div className={cn("font-medium", tones.title)}>{title}</div>}
        {children && <div className={cn("text-muted", title && "mt-0.5")}>{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 aria-label="loading" className={cn("inline-block size-3.5 animate-spin text-accent", className)} />;
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-md bg-panel-3/70", className)} />;
}

/** Placeholder rows for a table or list while it loads. */
export function SkeletonRows({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-2", className)} aria-label="loading" role="status">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-8 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  icon: Icon,
  action,
  children,
  className,
}: {
  title: string;
  icon?: LucideIcon;
  action?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-2 py-12 text-center", className)}>
      {Icon && (
        <div className="mb-1 flex size-11 items-center justify-center rounded-xl border border-line-strong bg-panel-2 text-muted">
          <Icon className="size-5" aria-hidden />
        </div>
      )}
      <div className="text-sm font-medium text-fg-strong">{title}</div>
      {children && <div className="max-w-md text-xs text-muted">{children}</div>}
      {action && <div className="mt-2 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
  icon: Icon,
}: {
  title: string;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  icon?: LucideIcon;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
      <div className="flex min-w-0 items-center gap-3">
        {Icon && (
          <div className="flex size-9 shrink-0 items-center justify-center rounded-lg border border-line-strong bg-panel-2 text-accent">
            <Icon className="size-[18px]" aria-hidden />
          </div>
        )}
        <div className="min-w-0">
          <h1 className="text-lg font-semibold tracking-tight text-fg-strong">{title}</h1>
          {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Kbd({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-sm border border-line-strong bg-panel-3 px-1 font-mono text-[10px] font-medium text-muted",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

/** Row of mutually exclusive or toggle buttons (universes, presets, resolution). */
export function SegmentedControl<T extends string>({
  options,
  value,
  onToggle,
  ariaLabel,
  disabled,
  size = "md",
  className,
}: {
  options: { value: T; label: React.ReactNode; title?: string }[];
  /** Selected value(s). */
  value: T | T[];
  onToggle: (v: T) => void;
  ariaLabel: string;
  disabled?: boolean;
  size?: "sm" | "md";
  className?: string;
}) {
  const selected = Array.isArray(value) ? value : [value];
  return (
    <div role="group" aria-label={ariaLabel} className={cn("inline-flex rounded-md border border-line bg-panel-2 p-0.5", className)}>
      {options.map((o) => {
        const on = selected.includes(o.value);
        return (
          <button
            key={o.value}
            type="button"
            title={o.title}
            disabled={disabled}
            aria-pressed={on}
            onClick={() => onToggle(o.value)}
            className={cn(
              "rounded-[5px] px-2.5 font-medium transition-colors disabled:opacity-50",
              size === "sm" ? "h-6 text-2xs" : "h-7 text-xs",
              on ? "bg-accent/15 text-accent-strong" : "text-muted hover:text-fg-strong",
            )}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

/** Labelled usage bar (used / max); turns amber at 90 %. */
export function Meter({ label, used, max }: { label: string; used: number; max: number }) {
  const pct = max > 0 ? Math.min(100, (used / max) * 100) : 0;
  return (
    <div>
      <div className="flex items-baseline justify-between text-xs">
        <span className="text-muted">{label}</span>
        <span className="num text-fg-strong">
          {used}
          <span className="text-faint"> / {max}</span>
        </span>
      </div>
      <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-panel-3">
        <div className={cn("h-full rounded-full transition-[width]", pct >= 90 ? "bg-warn" : "bg-accent")} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
