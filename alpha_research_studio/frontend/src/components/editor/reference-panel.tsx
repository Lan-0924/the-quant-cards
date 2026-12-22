"use client";

import * as Tabs from "@radix-ui/react-tabs";
import Link from "next/link";
import { useMemo, useState } from "react";

import { Input, Spinner } from "@/components/ui/primitives";
import type { LanguageIndex } from "@/lib/editor/language";
import { cn } from "@/lib/utils";

/** Searchable operator / datafield reference with click-to-insert. */
export function ReferencePanel({
  index,
  loading,
  onInsert,
  className,
}: {
  index: LanguageIndex | null;
  loading: boolean;
  onInsert: (text: string) => void;
  className?: string;
}) {
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();

  const operators = useMemo(() => {
    const ops = index?.bundle.operators ?? [];
    const hit = ops.filter((o) => !needle || o.name.includes(needle) || o.summary.toLowerCase().includes(needle));
    const groups = new Map<string, typeof hit>();
    for (const o of hit) groups.set(o.category_label, [...(groups.get(o.category_label) ?? []), o]);
    return [...groups.entries()];
  }, [index, needle]);

  const fields = useMemo(() => {
    const fs = (index?.bundle.datafields ?? []).filter((f) => f.available_aggregations.length > 0);
    return fs.filter((f) => !needle || f.name.includes(needle) || f.description.toLowerCase().includes(needle));
  }, [index, needle]);

  return (
    <section className={cn("flex min-h-0 flex-col rounded-lg border border-line bg-panel", className)}>
      <div className="border-b border-line p-2">
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search operators and datafields" aria-label="Search reference" />
      </div>
      {loading && (
        <div className="p-3">
          <Spinner />
        </div>
      )}
      {index && (
        <Tabs.Root defaultValue="operators" className="flex min-h-0 flex-1 flex-col">
          <Tabs.List className="flex border-b border-line px-2 text-xs">
            {[
              ["operators", `Operators (${operators.reduce((n, [, v]) => n + v.length, 0)})`],
              ["datafields", `Datafields (${fields.length})`],
            ].map(([value, label]) => (
              <Tabs.Trigger
                key={value}
                value={value}
                className="-mb-px border-b-2 border-transparent px-2 py-1.5 text-muted data-[state=active]:border-accent data-[state=active]:text-fg-strong"
              >
                {label}
              </Tabs.Trigger>
            ))}
          </Tabs.List>
          <Tabs.Content value="operators" className="min-h-0 flex-1 overflow-y-auto">
            {operators.map(([group, ops]) => (
              <div key={group}>
                <div className="sticky top-0 bg-panel-2 px-2 py-1 text-2xs font-semibold tracking-wider text-muted uppercase">{group}</div>
                <ul>
                  {ops.map((o) => (
                    <li key={o.name} className="group border-b border-line/60 px-2 py-1.5 hover:bg-panel-2">
                      <div className="flex items-center justify-between gap-2">
                        <button
                          type="button"
                          className="num truncate text-left text-xs text-accent hover:underline"
                          title={`Insert ${o.name}(…)`}
                          onClick={() => onInsert(`${o.name}(`)}
                        >
                          {o.syntax}
                        </button>
                        <Link href={`/docs/operators/${o.name}`} className="shrink-0 text-2xs text-faint hover:text-fg" target="_blank">
                          docs
                        </Link>
                      </div>
                      <p className="mt-0.5 line-clamp-2 text-2xs text-muted">{o.summary}</p>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </Tabs.Content>
          <Tabs.Content value="datafields" className="min-h-0 flex-1 overflow-y-auto">
            <ul>
              {fields.map((f) => (
                <li key={f.name} className="border-b border-line/60 px-2 py-1.5 hover:bg-panel-2">
                  <div className="flex items-center justify-between gap-2">
                    <button type="button" className="num text-xs text-syn-field hover:underline" onClick={() => onInsert(f.name)}>
                      {f.name}
                    </button>
                    <Link href={`/docs/datafields/${f.name}`} className="shrink-0 text-2xs text-faint hover:text-fg" target="_blank">
                      docs
                    </Link>
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-2xs text-muted">{f.description}</p>
                  <div className="mt-1 flex flex-wrap gap-1">
                    {f.available_aggregations.map((a) => (
                      <button
                        key={a}
                        type="button"
                        onClick={() => onInsert(`${f.name}:${a}`)}
                        className="num rounded-sm border border-line-strong px-1 text-2xs text-muted hover:border-accent hover:text-fg"
                        title={index.bundle.aggregations[a]}
                      >
                        :{a}
                      </button>
                    ))}
                  </div>
                </li>
              ))}
            </ul>
          </Tabs.Content>
        </Tabs.Root>
      )}
    </section>
  );
}
