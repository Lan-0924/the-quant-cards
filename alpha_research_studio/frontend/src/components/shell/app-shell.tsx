"use client";

import * as Dialog from "@radix-ui/react-dialog";
import {
  BookOpen,
  Database,
  GitCompareArrows,
  History,
  LayoutDashboard,
  Library,
  Lock,
  type LucideIcon,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  SquareTerminal,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Tip, TooltipProvider } from "@/components/ui/overlays";
import { Toaster } from "@/components/ui/toaster";
import { activeNavHref, NAV_GROUP_LABELS, NAV_ITEMS, type NavGroup } from "@/lib/routes";
import { cn } from "@/lib/utils";

import { ServiceStatus } from "./service-status";
import { UserMenu, type ShellUser } from "./user-menu";

const ICONS: Record<string, LucideIcon> = {
  "/": LayoutDashboard,
  "/editor": SquareTerminal,
  "/library": Library,
  "/simulations": History,
  "/compare": GitCompareArrows,
  "/docs": BookOpen,
  "/datasets": Database,
};

const COLLAPSE_KEY = "qc-studio:sidebar-collapsed";
const GROUPS: NavGroup[] = ["home", "research", "reference"];

function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="flex min-w-0 items-center gap-2.5" aria-label="QuantCard Alpha Research Studio, overview">
      <span
        aria-hidden
        className="flex size-6 shrink-0 items-center justify-center rounded-sm border border-accent/40 bg-accent/10 font-mono text-[10px] font-semibold tracking-tight text-accent-strong"
      >
        QC
      </span>
      {!compact && (
        <span className="min-w-0 truncate text-[13px] leading-none tracking-[-0.01em]">
          <span className="font-semibold text-fg-strong">QuantCard</span> <span className="text-muted">Studio</span>
        </span>
      )}
    </Link>
  );
}

function NavList({
  pathname,
  signedIn,
  compact = false,
  onNavigate,
}: {
  pathname: string;
  signedIn: boolean;
  compact?: boolean;
  onNavigate?: () => void;
}) {
  const active = activeNavHref(pathname);
  return (
    <nav aria-label="Main" className="flex flex-col gap-5">
      {GROUPS.map((group) => {
        const items = NAV_ITEMS.filter((i) => i.group === group);
        const label = NAV_GROUP_LABELS[group];
        return (
          <div key={group} className="flex flex-col gap-0.5">
            {label && !compact && <div className="px-2 pb-1.5 text-[10.5px] font-medium tracking-[0.08em] text-faint uppercase">{label}</div>}
            {label && compact && <div className="mx-auto mb-1 h-px w-5 bg-line-strong" aria-hidden />}
            {items.map((item) => {
              const Icon = ICONS[item.href] ?? LayoutDashboard;
              const on = item.href === active;
              const locked = item.private && !signedIn;
              const link = (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onNavigate}
                  aria-current={on ? "page" : undefined}
                  aria-label={compact ? item.label : undefined}
                  className={cn(
                    "group relative flex h-[30px] items-center gap-2.5 rounded-sm text-[13px] transition-colors",
                    compact ? "justify-center" : "px-2",
                    on ? "bg-accent/[0.12] font-medium text-fg-strong" : "text-muted hover:bg-panel-2 hover:text-fg-strong",
                  )}
                >
                  {on && !compact && <span aria-hidden className="absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-accent" />}
                  <Icon strokeWidth={1.75} className={cn("size-[15px] shrink-0", on ? "text-accent-strong" : "text-faint group-hover:text-muted")} aria-hidden />
                  {!compact && <span className="truncate">{item.label}</span>}
                  {!compact && locked && <Lock className="ml-auto size-3 text-faint" aria-label="requires sign-in" />}
                </Link>
              );
              return compact ? (
                <Tip key={item.href} side="right" content={<><b className="text-fg-strong">{item.label}</b> · {item.hint}</>}>
                  {link}
                </Tip>
              ) : (
                link
              );
            })}
          </div>
        );
      })}
    </nav>
  );
}

/** "Research / Simulation History": where you are, in the header. */
function Breadcrumb({ pathname }: { pathname: string }) {
  const item = NAV_ITEMS.find((i) => i.href === activeNavHref(pathname));
  if (!item) return null;
  const group = NAV_GROUP_LABELS[item.group];
  return (
    <nav aria-label="Breadcrumb" className="hidden min-w-0 items-center gap-2 text-[13px] sm:flex">
      {group && (
        <>
          <span className="text-muted">{group}</span>
          <span className="text-line-strong" aria-hidden>
            /
          </span>
        </>
      )}
      <span className="truncate text-fg-strong">{item.label}</span>
    </nav>
  );
}

export function AppShell({ user, children }: { user: ShellUser | null; children: React.ReactNode }) {
  const pathname = usePathname() ?? "/";
  const [collapsed, setCollapsed] = useState(false);
  const [drawer, setDrawer] = useState(false);

  useEffect(() => {
    // Restore after mount (localStorage is not available during SSR).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCollapsed(window.localStorage.getItem(COLLAPSE_KEY) === "1");
  }, []);
  const toggle = () =>
    setCollapsed((c) => {
      window.localStorage.setItem(COLLAPSE_KEY, c ? "0" : "1");
      return !c;
    });

  const signedIn = !!user;
  const onEditor = pathname === "/editor";

  return (
    <TooltipProvider delayDuration={250}>
      <div className="flex min-h-screen">
        {/* Desktop sidebar */}
        <aside
          className={cn(
            "surface-dark sticky top-0 hidden h-screen shrink-0 flex-col bg-panel transition-[width] duration-200 lg:flex",
            collapsed ? "w-[56px] px-2" : "w-[220px] px-3",
          )}
        >
          <div className={cn("flex h-12 items-center", collapsed ? "justify-center" : "px-2")}>
            <Logo compact={collapsed} />
          </div>
          {!onEditor && (
            <div className="mt-2 mb-5">
              {collapsed ? (
                <Tip side="right" content="New alpha">
                  <Button asChild variant="outline" size="icon" className="w-full rounded-sm border-accent/35 text-accent-strong">
                    <Link href="/editor" aria-label="New alpha">
                      <Plus />
                    </Link>
                  </Button>
                </Tip>
              ) : (
                <Link
                  href="/editor"
                  className="flex h-8 items-center gap-2 rounded-sm border border-accent/35 px-2 text-[13px] text-accent-strong transition-colors hover:bg-accent/10"
                >
                  <Plus strokeWidth={1.75} className="size-[15px]" aria-hidden />
                  New alpha
                </Link>
              )}
            </div>
          )}
          <div className="min-h-0 flex-1 overflow-y-auto">
            <NavList pathname={pathname} signedIn={signedIn} compact={collapsed} />
          </div>
          <div className="border-t border-line/70 py-2">
            <Tip side="right" content={collapsed ? "Expand sidebar" : null}>
              <button
                type="button"
                onClick={toggle}
                aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                className={cn(
                  "flex h-8 w-full items-center gap-2.5 rounded-sm text-xs text-faint hover:bg-panel-2 hover:text-fg",
                  collapsed ? "justify-center" : "px-2",
                )}
              >
                {collapsed ? <PanelLeftOpen strokeWidth={1.75} className="size-[15px]" /> : <PanelLeftClose strokeWidth={1.75} className="size-[15px]" />}
                {!collapsed && "Collapse"}
              </button>
            </Tip>
          </div>
        </aside>

        {/* Mobile drawer */}
        <Dialog.Root open={drawer} onOpenChange={setDrawer}>
          <Dialog.Portal>
            <Dialog.Overlay className="fixed inset-0 z-40 bg-black/60 lg:hidden" />
            <Dialog.Content className="surface-dark fixed inset-y-0 left-0 z-50 flex w-[260px] flex-col bg-panel px-3 lg:hidden">
              <Dialog.Title className="sr-only">Navigation</Dialog.Title>
              <div className="flex h-12 items-center justify-between px-2">
                <Logo />
                <Dialog.Close asChild>
                  <Button variant="ghost" size="icon-sm" aria-label="Close navigation">
                    <X />
                  </Button>
                </Dialog.Close>
              </div>
              <Link
                href="/editor"
                onClick={() => setDrawer(false)}
                className="mt-2 mb-5 flex h-8 items-center gap-2 rounded-sm border border-accent/35 px-2 text-[13px] text-accent-strong hover:bg-accent/10"
              >
                <Plus strokeWidth={1.75} className="size-[15px]" aria-hidden />
                New alpha
              </Link>
              <NavList pathname={pathname} signedIn={signedIn} onNavigate={() => setDrawer(false)} />
            </Dialog.Content>
          </Dialog.Portal>
        </Dialog.Root>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="surface-dark sticky top-0 z-30 flex h-12 items-center gap-3 border-b border-line bg-panel px-4 lg:px-8">
            <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open navigation" onClick={() => setDrawer(true)}>
              <Menu />
            </Button>
            <div className="lg:hidden">
              <Logo compact />
            </div>
            <Breadcrumb pathname={pathname} />
            <div className="ml-auto flex items-center gap-4">
              <ServiceStatus />
              <UserMenu user={user} />
            </div>
          </header>
          <main className={cn("mx-auto w-full flex-1 px-4 py-5 lg:px-8", onEditor ? "max-w-none" : "max-w-[1400px]")}>{children}</main>
          <footer className="border-t border-line px-4 py-3 text-2xs text-faint lg:px-8">
            Research tool on QuantCard&apos;s Binance USDT-M perpetuals dataset. Simulated, historical results; not investment advice.
          </footer>
        </div>
      </div>
      <Toaster />
    </TooltipProvider>
  );
}
