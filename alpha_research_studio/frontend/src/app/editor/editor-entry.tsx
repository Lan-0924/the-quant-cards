"use client";

import Link from "next/link";

import { Notice, Skeleton } from "@/components/ui/primitives";
import { ApiError, describeError } from "@/lib/api/client";
import { useAlpha } from "@/lib/api/queries";

import { EditorWorkspace } from "./editor-workspace";

/** Opens the editor on a saved alpha (`?alpha=`) once it has loaded, or on a plain expression. */
export function EditorEntry({ initialExpression, alphaId, signedIn }: { initialExpression: string | null; alphaId: string | null; signedIn: boolean }) {
  const alpha = useAlpha(signedIn ? alphaId : null);
  if (!alphaId || !signedIn) return <EditorWorkspace initialExpression={initialExpression} signedIn={signedIn} />;
  if (alpha.isPending) {
    return (
      <div className="space-y-4" role="status" aria-label="Loading alpha">
        <Skeleton className="h-12 w-full" />
        <Skeleton className="h-[200px] w-full" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }
  if (alpha.isError) {
    const notFound = alpha.error instanceof ApiError && alpha.error.status === 404;
    return (
      <Notice tone="error" title={notFound ? "Alpha not found" : "Could not load the alpha"}>
        {notFound ? "It does not exist or belongs to another account. " : `${describeError(alpha.error)} `}
        <Link className="text-accent hover:underline" href="/editor">
          Open an empty editor
        </Link>
      </Notice>
    );
  }
  return (
    <EditorWorkspace key={alpha.data.id} initialExpression={alpha.data.latest_version.expression} signedIn={signedIn} alpha={alpha.data} />
  );
}
