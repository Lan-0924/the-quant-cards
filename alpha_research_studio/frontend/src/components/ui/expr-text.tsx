import { cn } from "@/lib/utils";

const TOKEN = /([A-Za-z_][A-Za-z0-9_]*(?::[A-Za-z_]+)?|\d+(?:\.\d+)?|\s+|.)/g;

/**
 * A read-only alpha expression in the editor's syntax palette: operators soft blue, datafields violet
 * (aggregation suffix dimmer), numbers amber, parameter names and punctuation slate. The full text is
 * kept in the DOM in order, so copy/paste and text search behave as for plain text.
 */
export function ExprText({ expression, className, title }: { expression: string; className?: string; title?: string }) {
  const tokens = expression.match(TOKEN) ?? [expression];
  return (
    <code className={cn("font-mono tabular-nums", className)} title={title}>
      {tokens.map((t, i) => {
        if (/^\s+$/.test(t)) return t;
        const next = tokens.slice(i + 1).find((x) => x.trim() !== "");
        if (/^[A-Za-z_]/.test(t)) {
          if (next === "(") return <span key={i} className="text-syn-operator">{t}</span>;
          if (next === "=") return <span key={i} className="text-syn-parameter">{t}</span>;
          const [field, agg] = t.split(":");
          return (
            <span key={i} className="text-syn-field">
              {field}
              {agg !== undefined && <span className="text-syn-aggregation">:{agg}</span>}
            </span>
          );
        }
        if (/^\d/.test(t)) return <span key={i} className="text-syn-number">{t}</span>;
        return <span key={i} className="text-faint">{t}</span>;
      })}
    </code>
  );
}
