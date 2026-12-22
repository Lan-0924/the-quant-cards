import type { Metadata } from "next";

import { SimulationResult } from "./simulation-result";

export const metadata: Metadata = { title: "Simulation" };

export default async function SimulationPage(props: PageProps<"/simulations/[id]">) {
  const { id } = await props.params;
  return <SimulationResult id={id} />;
}
