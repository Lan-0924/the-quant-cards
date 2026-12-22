import { BookOpen } from "lucide-react";
import type { Metadata } from "next";

import { DocsIndex } from "@/components/docs/docs-index";
import { Notice, PageHeader } from "@/components/ui/primitives";
import type { DatafieldSummary, OperatorSummary } from "@/lib/api/types";
import { backendGet } from "@/lib/server/backend";

export const metadata: Metadata = { title: "Documentation" };

export default async function DocsPage(props: PageProps<"/docs">) {
  const params = await props.searchParams;
  const tab = params.tab === "datafields" ? "datafields" : "operators";
  const [ops, fields] = await Promise.all([
    backendGet<OperatorSummary[]>("registry/operators"),
    backendGet<DatafieldSummary[]>("registry/datafields"),
  ]);
  return (
    <>
      <PageHeader
        icon={BookOpen}
        title="Documentation"
        subtitle="Every operator and datafield available in expressions, generated from the QuantCard engine and feature code."
      />
      {!ops.ok || !fields.ok ? (
        <Notice tone="error" title="Documentation unavailable">
          {!ops.ok ? ops.message : !fields.ok ? fields.message : ""}
        </Notice>
      ) : (
        <DocsIndex operators={ops.data} datafields={fields.data} initialTab={tab} />
      )}
    </>
  );
}
