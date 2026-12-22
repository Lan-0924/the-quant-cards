"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { Badge, EmptyState, Input } from "@/components/ui/primitives";
import type { DatafieldSummary, OperatorSummary } from "@/lib/api/types";
import { cn } from "@/lib/utils";

type Tab = "operators" | "datafields";

export function DocsIndex({
  operators,
  datafields,
  initialTab,
}: {
  operators: OperatorSummary[];
  datafields: DatafieldSummary[];
  initialTab: Tab;
}) {
  const [tab, setTab] = useState<Tab>(initialTab);
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();

  const opGroups = useMemo(() => {
    const groups = new Map<string, OperatorSummary[]>();
    for (const o of operators) {
      if (needle && !o.name.includes(needle) && !o.summary.toLowerCase().includes(needle)) continue;
      groups.set(o.category_label, [...(groups.get(o.category_label) ?? []), o]);
    }
    return [...groups.entries()];
  }, [operators, needle]);

  const fieldGroups = useMemo(() => {
    const groups = new Map<string, DatafieldSummary[]>();
    for (const f of datafields) {
      if (needle && !f.name.includes(needle) && !f.description.toLowerCase().includes(needle)) continue;
      groups.set(f.category_label, [...(groups.get(f.category_label) ?? []), f]);
    }
    return [...groups.entries()];
  }, [datafields, needle]);

  const empty = tab === "operators" ? opGroups.length === 0 : fieldGroups.length === 0;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex rounded-md border border-line-strong p-0.5 text-xs" role="tablist">
          {(
            [
              ["operators", `Operators (${operators.length})`],
              ["datafields", `Datafields (${datafields.length})`],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              role="tab"
              aria-selected={tab === value}
              onClick={() => setTab(value)}
              className={cn("rounded-sm px-2.5 py-1", tab === value ? "bg-panel-2 text-fg-strong" : "text-muted hover:text-fg")}
            >
              {label}
            </button>
          ))}
        </div>
        <Input className="max-w-xs" value={q} onChange={(e) => setQ(e.target.value)} placeholder={`Search ${tab}`} aria-label="Search documentation" />
        <Link href="/docs/language" className="ml-auto text-xs text-accent hover:underline">
          Expression language guide →
        </Link>
      </div>

      {empty && <EmptyState icon={Search} title="No matches">Try another search term.</EmptyState>}

      {tab === "operators" &&
        opGroups.map(([group, ops]) => (
          <section key={group}>
            <h2 className="mb-1 text-2xs font-semibold tracking-wider text-muted uppercase">{group}</h2>
            <div className="overflow-hidden rounded-lg border border-line">
              <table className="data-table">
                <tbody>
                  {ops.map((o) => (
                    <tr key={o.name}>
                      <td className="w-[38%] align-top">
                        <Link href={`/docs/operators/${o.name}`} className="num text-accent hover:underline">
                          {o.syntax}
                        </Link>
                      </td>
                      <td className="align-top text-muted">
                        {o.summary}
                        {o.returns_boolean && (
                          <Badge className="ml-2" tone="accent">
                            1/0
                          </Badge>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}

      {tab === "datafields" &&
        fieldGroups.map(([group, fields]) => (
          <section key={group}>
            <h2 className="mb-1 text-2xs font-semibold tracking-wider text-muted uppercase">{group}</h2>
            <div className="overflow-hidden rounded-lg border border-line">
              <table className="data-table">
                <tbody>
                  {fields.map((f) => (
                    <tr key={f.name}>
                      <td className="w-[22%] align-top">
                        <Link href={`/docs/datafields/${f.name}`} className="num text-syn-field hover:underline">
                          {f.name}
                        </Link>
                      </td>
                      <td className="align-top text-muted">{f.description}</td>
                      <td className="w-[22%] align-top text-2xs text-faint">{f.unit}</td>
                      <td className="w-[18%] align-top">
                        <span className="num text-2xs text-muted">
                          {f.aggregations.map((a) => (
                            <span key={a} className={cn("mr-1", !f.available_aggregations.includes(a) && "text-neg line-through")}>
                              :{a}
                            </span>
                          ))}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ))}
    </div>
  );
}
