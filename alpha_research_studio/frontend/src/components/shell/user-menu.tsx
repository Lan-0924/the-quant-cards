"use client";

import { LogIn, LogOut, UserRound } from "lucide-react";
import Link from "next/link";
import { startTransition } from "react";

import { signOutAction } from "@/app/actions";
import { Button } from "@/components/ui/button";
import { Menu, MenuContent, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from "@/components/ui/overlays";

export interface ShellUser {
  name: string | null;
  email: string | null;
}

export function UserMenu({ user }: { user: ShellUser | null }) {
  if (!user) {
    return (
      <Button asChild size="sm" variant="primary" className="rounded-sm">
        <Link href="/signin">
          <LogIn /> Sign in
        </Link>
      </Button>
    );
  }
  const initial = (user.name || user.email || "?").slice(0, 1).toUpperCase();
  return (
    <Menu>
      <MenuTrigger asChild>
        <button
          type="button"
          aria-label="Account menu"
          className="flex h-8 items-center gap-2 rounded-sm px-1 text-[13px] text-muted transition-colors hover:bg-panel-2 hover:text-fg-strong"
        >
          <span className="flex size-6 items-center justify-center rounded-sm border border-accent/30 bg-accent/15 font-mono text-[11px] font-medium text-accent-strong">
            {initial}
          </span>
          <span className="hidden max-w-36 truncate sm:inline">{user.name || user.email}</span>
        </button>
      </MenuTrigger>
      <MenuContent>
        <MenuLabel>
          <div className="truncate font-medium text-fg-strong">{user.name || "Signed in"}</div>
          {user.email && <div className="truncate">{user.email}</div>}
        </MenuLabel>
        <MenuSeparator />
        <MenuItem asChild>
          <Link href="/account">
            <UserRound /> Account &amp; quota
          </Link>
        </MenuItem>
        <MenuItem onSelect={() => startTransition(() => signOutAction())}>
          <LogOut /> Sign out
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
