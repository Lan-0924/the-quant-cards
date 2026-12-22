import type { Metadata } from "next";
import { Play, SquareTerminal } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { DocText } from "@/components/docs/doc-text";
import { Button } from "@/components/ui/button";
import { Badge, Notice, PageHeader, Panel } from "@/components/ui/primitives";
import type { OperatorDoc } from "@/lib/api/types";
import { backendGet } from "@/lib/server/backend";

export async function generateMetadata(props: PageProps<"/docs/operators/[name]">): Promise<Metadata> {
  const { name } = await props.params;
  return { title: `${name} · Operators` };
}

export default async function OperatorPage(props: PageProps<"/docs/operators/[name]">) {
  const { name } = await props.params;
  if (!/^[a-z0-9_]{1,64}$/.test(name)) notFound();
  const res = await backendGet<OperatorDoc>(`registry/operators/${name}`);
  if (!res.ok && res.status === 404) notFound();
  if (!res.ok) return <Notice tone="error" title="Documentation unavailable">{res.message}</Notice>;
  const op = res.data;

  return (
    <div className="mx-auto max-w-4xl">
      <div className="mb-2 text-xs">
        <Link href="/docs" className="text-muted hover:text-fg">
          Documentation
        </Link>
        <span className="text-faint"> / operators / </span>
        <span className="text-fg">{op.name}</span>
      </div>
      <PageHeader
        title={op.name}
        subtitle={op.summary}
        actions={
          <>
            <Badge>{op.category_label}</Badge>
            {op.returns_boolean && <Badge tone="accent">returns 1/0</Badge>}
            {op.examples[0] && (
              <Button asChild size="sm" variant="primary">
                <Link href={`/editor?expr=${encodeURIComponent(op.examples[0])}`}>
                  <SquareTerminal /> Try in workspace
                </Link>
              </Button>
            )}
          </>
        }
      />
      <div className="space-y-3">
        <Panel title="Syntax">
          <pre className="surface-dark num rounded-md bg-panel px-3 py-2 text-sm text-fg-strong">{op.syntax}</pre>
          <dl className="mt-2 grid grid-cols-[8rem_1fr] gap-y-1 text-xs">
            <dt className="text-muted">Axis</dt>
            <dd>{op.axis_label}</dd>
            <dt className="text-muted">Output</dt>
            <dd>{op.returns_boolean ? "1/0 values (boolean)" : "numeric"}</dd>
            <dt className="text-muted">Sign behaviour</dt>
            <dd className="num">{op.sign_behavior}</dd>
          </dl>
        </Panel>

        {op.details && (
          <Panel title="Definition">
            <div className="prose-studio text-xs">
              <DocText text={op.details} />
            </div>
          </Panel>
        )}

        <Panel title="Inputs and parameters" bodyClassName="p-0">
          <table className="data-table">
            <thead>
              <tr>
                <th className="font-medium">Name</th>
                <th className="font-medium">Kind</th>
                <th className="font-medium">Default</th>
                <th className="font-medium">Description</th>
              </tr>
            </thead>
            <tbody>
              {op.operands.map((o) => (
                <tr key={o.name}>
                  <td className="num">{o.name}</td>
                  <td className="text-muted">input · {o.accepts_scalar ? "expression or number" : "expression"}</td>
                  <td className="text-faint">—</td>
                  <td className="text-muted">{o.description || "—"}</td>
                </tr>
              ))}
              {op.parameters.map((p) => (
                <tr key={p.name}>
                  <td className="num">{p.name}=</td>
                  <td className="text-muted">
                    parameter · {p.type}
                    {p.required && <span className="text-warn"> · required</span>}
                  </td>
                  <td className="num text-muted">{p.required ? "—" : (p.default_label ?? String(p.default))}</td>
                  <td className="text-muted">{p.description || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>

        {op.sections.map((s) => (
          <Panel key={s.title} title={s.title}>
            <div className="prose-studio text-xs">
              <DocText text={s.body} />
            </div>
          </Panel>
        ))}

        {op.examples.length > 0 && (
          <Panel title="Examples">
            <ul className="space-y-2">
              {op.examples.map((e) => (
                <li key={e} className="flex items-center justify-between gap-2">
                  <code className="num min-w-0 overflow-x-auto text-xs text-fg-strong">{e}</code>
                  <Button asChild size="sm" variant="ghost">
                    <Link href={`/editor?expr=${encodeURIComponent(e)}`}>
                      <Play /> Try it
                    </Link>
                  </Button>
                </li>
              ))}
            </ul>
          </Panel>
        )}
        <p className="num text-2xs text-faint">Implementation: {op.source}</p>
      </div>
    </div>
  );
}
