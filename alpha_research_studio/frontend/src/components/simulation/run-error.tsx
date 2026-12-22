import Link from "next/link";

import { Notice } from "@/components/ui/primitives";
import { ApiError, describeError } from "@/lib/api/client";

/** Why a submission failed: busy service and quota limits are warnings, everything else an error. */
export function RunErrorNotice({ error }: { error: unknown }) {
  const api = error instanceof ApiError ? error : null;
  return (
    <Notice
      tone={api && (api.isBusy || api.isQuota) ? "warn" : "error"}
      title={api?.isBusy ? "Simulation service busy" : api?.isQuota ? "Limit reached" : "Could not start the simulation"}
    >
      {describeError(error)}
      {api?.isSignInRequired && (
        <>
          {" "}
          <Link className="text-accent hover:underline" href="/signin">
            Sign in again
          </Link>
        </>
      )}
    </Notice>
  );
}
