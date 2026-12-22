import { Library } from "lucide-react";
import type { Metadata } from "next";

import { PageHeader } from "@/components/ui/primitives";

import { AlphaLibrary } from "./alpha-library";

export const metadata: Metadata = { title: "Alpha Library" };

export default function Page() {
  return (
    <>
      <PageHeader icon={Library} title="Alpha Library" subtitle="Your saved alphas, private to you. Every change to an expression is kept as a version." />
      <AlphaLibrary />
    </>
  );
}
