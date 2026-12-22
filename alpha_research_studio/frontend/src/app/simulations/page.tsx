import { History } from "lucide-react";
import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/primitives";

import { SimulationHistory } from "./simulation-history";

export const metadata: Metadata = { title: "Simulation History" };

export default function Page() {
  return (
    <>
      <PageHeader icon={History} title="Simulation History" subtitle="Every simulation you have run. Tick two to eight completed runs to compare them." />
      <SimulationHistory />
    </>
  );
}
