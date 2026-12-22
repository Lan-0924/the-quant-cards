import { CheckCircle2, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";

import { auth, signIn } from "@/auth";
import { Button } from "@/components/ui/button";
import { Input, Notice } from "@/components/ui/primitives";
import { devLoginEnabled } from "@/lib/server/env";

export const metadata: Metadata = { title: "Sign in" };

function safeCallback(raw: string | string[] | undefined): string {
  const value = Array.isArray(raw) ? raw[0] : raw;
  // Only same-site relative paths (no protocol-relative or absolute URLs).
  return value && value.startsWith("/") && !value.startsWith("//") ? value : "/editor";
}

const ERROR_TEXT: Record<string, string> = {
  AccessDenied:
    "Sign-in was refused. Use a Google account with a verified email address, or try again later if the research service is unavailable.",
  Configuration: "Sign-in is not configured on this deployment.",
};

export default async function SignInPage(props: PageProps<"/signin">) {
  const params = await props.searchParams;
  const callbackUrl = safeCallback(params.callbackUrl);
  const session = await auth();
  if (session?.user?.studioSub) redirect(callbackUrl);
  const errorKey = Array.isArray(params.error) ? params.error[0] : params.error;
  const dev = devLoginEnabled();

  return (
    <div className="mx-auto mt-6 grid max-w-4xl items-center gap-8 md:mt-12 md:grid-cols-[1fr_380px]">
      <div className="hidden md:block">
        <h1 className="text-2xl font-semibold tracking-tight text-fg-strong">Your private alpha lab</h1>
        <p className="mt-2 max-w-md text-sm text-muted">
          Writing and validating expressions is open to everyone. Signing in unlocks the rest:
        </p>
        <ul className="mt-5 space-y-3 text-sm">
          {[
            "Run simulations on U20, U50, U80 and U100",
            "Keep a private library of alphas with versions",
            "Revisit every run and compare them side by side",
          ].map((t) => (
            <li key={t} className="flex items-start gap-2.5 text-fg">
              <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-pos" /> {t}
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-xl border border-line bg-panel p-6 shadow-pop">
        <h2 className="text-base font-semibold text-fg-strong">Sign in</h2>
        <p className="mt-1 text-xs text-muted">Your account is created automatically the first time you sign in.</p>
        <div className="mt-5 space-y-3">
          {errorKey && (
            <Notice tone="error" title="Could not sign in">
              {ERROR_TEXT[errorKey] ?? "Please try again."}
            </Notice>
          )}
          <form
            action={async () => {
              "use server";
              await signIn("google", { redirectTo: callbackUrl });
            }}
          >
            <Button type="submit" variant="primary" size="lg" className="w-full">
              <svg viewBox="0 0 24 24" aria-hidden className="size-4">
                <path fill="currentColor" d="M21.35 11.1H12v2.98h5.35c-.23 1.4-1.65 4.1-5.35 4.1-3.22 0-5.85-2.67-5.85-5.96S8.78 6.26 12 6.26c1.83 0 3.06.78 3.76 1.45l2.57-2.47C16.68 3.7 14.55 2.75 12 2.75 6.9 2.75 2.75 6.9 2.75 12S6.9 21.25 12 21.25c5.33 0 8.86-3.74 8.86-9.02 0-.6-.07-1.06-.16-1.53z" />
              </svg>
              Continue with Google
            </Button>
          </form>
          {dev && (
            <form
              className="space-y-2 border-t border-line pt-4"
              action={async (formData: FormData) => {
                "use server";
                await signIn("dev", { email: String(formData.get("email") ?? ""), redirectTo: callbackUrl });
              }}
            >
              <div className="text-2xs font-medium text-warn">Local test identity (development only)</div>
              <Input name="email" type="email" required placeholder="tester@example.com" aria-label="Test email" />
              <Button type="submit" className="w-full">
                Sign in with test identity
              </Button>
            </form>
          )}
          <p className="flex items-start gap-2 pt-1 text-2xs text-faint">
            <ShieldCheck className="size-3.5 shrink-0" /> Only your Google name and email address are stored, to identify your account.
          </p>
        </div>
      </div>
    </div>
  );
}
