import Link from "next/link";

import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-24 text-center">
      <div className="num text-3xl font-semibold text-faint">404</div>
      <h1 className="text-sm font-semibold text-fg-strong">Page not found</h1>
      <p className="max-w-sm text-xs text-muted">The page does not exist, or it belongs to another account.</p>
      <div className="mt-2 flex gap-2">
        <Button asChild size="sm" variant="primary">
          <Link href="/">Overview</Link>
        </Button>
        <Button asChild size="sm">
          <Link href="/docs">Documentation</Link>
        </Button>
      </div>
    </div>
  );
}
