import type { Metadata } from "next";
import { Play, SquareTerminal } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Badge, Notice, PageHeader, Panel } from "@/components/ui/primitives";
import type { DatafieldDoc } from "@/lib/api/types";
import { backendGet } from "@/lib/server/backend";

export async function generateMetadata(props: PageProps<"/docs/datafields/[name]">): Promise<Metadata> {
  const { name } = await props.params;
  return { title: `${name} · Datafields` };
}

export default async function DatafieldPage(props: PageProps<"/docs/datafields/[name]">) {
  const { name } = await props.params;
  if (!/^[a-z0-9_]{1,64}$/.test(name)) notFound();
  const res = await backendGet<DatafieldDoc>(`registry/datafields/${name}`);
  if (!res.ok && res.status === 404) notFound();
  if (!res.ok) return <Notice tone="error" title="Documentation unavailable">{res.message}</Notice>;
  const f = res.data;

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-2 text-xs">
        <Link href="/docs?tab=datafields" className="text-muted hover:text-fg">
          Documentation
        </Link>
        <span className="text-faint"> / datafields / </span>
        <span className="text-fg">{f.name}</span>
      </div>
      <PageHeader
        title={f.name}
        subtitle={f.description}
        actions={
          <>
            <Badge>{f.category_label}</Badge>
            {f.examples[0] && (
              <Button asChild size="sm" variant="primary">
                <Link href={`/editor?expr=${encodeURIComponent(f.examples[0])}`}>
                  <SquareTerminal /> Try in workspace
                </Link>
              </Button>
            )}
          </>
        }
      />
      <div className="space-y-3">
        <Panel title="Definition">
          <dl className="grid grid-cols-[9rem_1fr] gap-y-1.5 text-xs">
            <dt className="text-muted">Formula (5-min bar)</dt>
            <dd className="num text-fg-strong">{f.formula}</dd>
            <dt className="text-muted">Unit</dt>
            <dd>{f.unit}</dd>
            <dt className="text-muted">Kline inputs</dt>
            <dd className="num">{f.inputs.join(", ")}</dd>
            {f.notes && (
              <>
                <dt className="text-muted">Notes</dt>
                <dd>{f.notes}</dd>
              </>
            )}
          </dl>
          <p className="mt-3 text-xs text-muted">{f.computation_note}</p>
          <p className="mt-1 text-2xs text-faint">{f.eps}.</p>
        </Panel>

        <Panel title="Aggregations" bodyClassName="p-0">
          <table className="data-table">
            <tbody>
              {f.aggregations.map((a) => {
                const available = f.available_aggregations.includes(a);
                return (
                  <tr key={a}>
                    <td className="num w-48">
                      {f.name}:{a}
                    </td>
                    <td className="text-muted">{f.aggregation_semantics[a]}</td>
                    <td className="w-28 text-right">
                      {available ? <Badge tone="pos">available</Badge> : <Badge tone="neg">not on server</Badge>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>

        <Panel title="Example">
          {f.examples.map((e) => (
            <div key={e} className="flex items-center justify-between gap-2">
              <code className="num text-xs text-fg-strong">{e}</code>
              <Button asChild size="sm" variant="ghost">
                <Link href={`/editor?expr=${encodeURIComponent(e)}`}>
                      <Play /> Try it
                    </Link>
              </Button>
            </div>
          ))}
        </Panel>
        <p className="num text-2xs text-faint">Implementation: {f.source}</p>
      </div>
    </div>
  );
}
