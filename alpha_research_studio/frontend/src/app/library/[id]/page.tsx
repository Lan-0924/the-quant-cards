import type { Metadata } from "next";

import { AlphaDetailView } from "./alpha-detail";

export const metadata: Metadata = { title: "Alpha" };

export default async function AlphaPage(props: PageProps<"/library/[id]">) {
  const { id } = await props.params;
  return <AlphaDetailView id={id} />;
}
