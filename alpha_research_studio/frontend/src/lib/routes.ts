/** Navigation and route access rules (shared by the proxy and the UI). */

export type NavGroup = "home" | "research" | "reference";

export interface NavItem {
  href: string;
  label: string;
  /** Requires sign-in (also enforced by the proxy through `isPrivatePath`). */
  private: boolean;
  group: NavGroup;
  /** One-line description shown in tooltips and on the overview. */
  hint: string;
}

export const NAV_ITEMS: NavItem[] = [
  { href: "/", label: "Overview", private: false, group: "home", hint: "Start here: what the studio does and your recent work" },
  { href: "/editor", label: "Workspace", private: false, group: "research", hint: "Write an alpha, run it and see results in one place" },
  { href: "/library", label: "Alpha Library", private: true, group: "research", hint: "Your saved alphas and their versions" },
  { href: "/simulations", label: "Simulation History", private: true, group: "research", hint: "Every simulation you have run" },
  { href: "/compare", label: "Compare", private: true, group: "research", hint: "Metrics and equity curves side by side" },
  { href: "/docs", label: "Documentation", private: false, group: "reference", hint: "Operators, datafields and the expression language" },
  { href: "/datasets", label: "Dataset Explorer", private: false, group: "reference", hint: "Coverage, universes and methodology" },
];

export const NAV_GROUP_LABELS: Record<NavGroup, string | null> = { home: null, research: "Research", reference: "Reference" };

/** Active nav item for a path: the longest matching href. */
export function activeNavHref(pathname: string): string | null {
  let best: string | null = null;
  for (const item of NAV_ITEMS) {
    const hit = item.href === "/" ? pathname === "/" : pathname === item.href || pathname.startsWith(`${item.href}/`);
    if (hit && (best === null || item.href.length > best.length)) best = item.href;
  }
  return best;
}

/** Pages that need a signed-in user. The editor is public (write + validate); Run/Save prompt sign-in. */
const PRIVATE_PREFIXES = ["/library", "/simulations", "/compare", "/account"];

export function isPrivatePath(pathname: string): boolean {
  return PRIVATE_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

/** Constant-time-ish basic-auth check for the optional maintenance gate. */
export function gateAllows(authorization: string | null, gate: string): boolean {
  if (!authorization?.startsWith("Basic ")) return false;
  let decoded = "";
  try {
    decoded = atob(authorization.slice(6).trim());
  } catch {
    return false;
  }
  if (decoded.length !== gate.length) return false;
  let diff = 0;
  for (let i = 0; i < gate.length; i++) diff |= decoded.charCodeAt(i) ^ gate.charCodeAt(i);
  return diff === 0;
}
