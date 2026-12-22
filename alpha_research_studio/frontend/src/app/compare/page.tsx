import type { Metadata } from "next";

import { Comparison } from "./comparison";

export const metadata: Metadata = { title: "Compare" };

export default async function ComparePage(props: PageProps<"/compare">) {
  const sp = await props.searchParams;
  const first = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);
  const ids = (first(sp.ids) ?? "")
    .split(",")
    .map((s) => s.trim())
    .filter((s) => /^[A-Za-z0-9]{1,32}$/.test(s))
    .slice(0, 8);
  const group = first(sp.group);
  return <Comparison ids={ids} group={group && /^[A-Za-z0-9]{1,32}$/.test(group) ? group : null} />;
}
