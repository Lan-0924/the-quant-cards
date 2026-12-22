"use client";

import { Button } from "@/components/ui/button";

/** Route-level error boundary: a generic message (details stay in the server logs). */
export default function RouteError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-24 text-center">
      <h1 className="text-sm font-semibold text-fg-strong">Something went wrong</h1>
      <p className="max-w-sm text-xs text-muted">The page could not be displayed. Try again; if it keeps failing, the research service may be down.</p>
      <Button size="sm" className="mt-2" onClick={reset}>
        Try again
      </Button>
    </div>
  );
}
