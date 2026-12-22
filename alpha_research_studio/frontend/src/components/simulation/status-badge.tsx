import { Badge } from "@/components/ui/primitives";
import type { SimulationStatus } from "@/lib/api/types";

const TONES = { pending: "warn", running: "accent", completed: "pos", failed: "neg" } as const;
const LABELS = { pending: "queued", running: "running", completed: "completed", failed: "failed" } as const;

export function StatusBadge({ status }: { status: SimulationStatus }) {
  return <Badge tone={TONES[status]}>{LABELS[status]}</Badge>;
}
