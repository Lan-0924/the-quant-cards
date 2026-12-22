import { SquareTerminal } from "lucide-react";
import type { Metadata } from "next";

import { auth } from "@/auth";
import { PageHeader } from "@/components/ui/primitives";

import { EditorEntry } from "./editor-entry";

export const metadata: Metadata = { title: "Workspace" };

export default async function EditorPage(props: PageProps<"/editor">) {
  const params = await props.searchParams;
  const raw = Array.isArray(params.expr) ? params.expr[0] : params.expr;
  const initial = typeof raw === "string" ? raw.slice(0, 4000) : null;
  const rawAlpha = Array.isArray(params.alpha) ? params.alpha[0] : params.alpha;
  const alphaId = typeof rawAlpha === "string" && /^[A-Za-z0-9]{1,32}$/.test(rawAlpha) ? rawAlpha : null;
  const session = await auth();
  return (
    <>
      <PageHeader
        icon={SquareTerminal}
        title="Workspace"
        subtitle="Write an alpha over QuantCard datafields and operators, run it and read the results without leaving the page."
      />
      <EditorEntry initialExpression={initial} alphaId={alphaId} signedIn={!!session?.user?.studioSub} />
    </>
  );
}
