import type { Metadata } from "next";

import { LogOut, ShieldCheck, UserRound } from "lucide-react";

import { signOutAction } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { PageHeader, Panel } from "@/components/ui/primitives";

import { AccountDetails } from "./account-details";

export const metadata: Metadata = { title: "Account" };

export default function AccountPage() {
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Account"
        icon={UserRound}
        subtitle="Your Google identity, simulation quota and data"
        actions={
          <form action={signOutAction}>
            <Button type="submit" size="sm">
              <LogOut /> Sign out
            </Button>
          </form>
        }
      />
      <AccountDetails />
      <Panel icon={ShieldCheck} title="About your data" className="mt-4">
        <p className="text-xs text-muted">
          Your alphas, simulations and comparisons are private to your account. Deleting the account permanently removes
          all of them.
        </p>
      </Panel>
    </div>
  );
}
