"use client";

import { Toaster as Sonner } from "sonner";

/** App-wide toasts (saved, copied, submitted, errors). Call `toast(...)` from "sonner". */
export function Toaster() {
  return (
    <Sonner
      theme="dark"
      position="bottom-right"
      closeButton
      toastOptions={{
        classNames: {
          toast: "rounded-lg! border! border-line-strong! bg-panel-2! text-fg! shadow-pop! text-xs!",
          title: "text-fg-strong! font-medium!",
          description: "text-muted!",
          actionButton: "bg-accent! text-accent-ink!",
          closeButton: "bg-panel-3! border-line-strong! text-muted!",
        },
      }}
    />
  );
}
