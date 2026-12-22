"use client";

import * as Tabs from "@radix-ui/react-tabs";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  BookOpen,
  ChevronDown,
  CircleAlert,
  Copy,
  ExternalLink,
  History,
  Lightbulb,
  LineChart,
  LogIn,
  Play,
  Save,
  SlidersHorizontal,
  Sparkles,
  WandSparkles,
} from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { toast } from "sonner";

import type { ExpressionEditorHandle } from "@/components/editor/expression-editor";
import { ReferencePanel } from "@/components/editor/reference-panel";
import { ValidationPanel } from "@/components/editor/validation-panel";
import { SaveAlphaDialog } from "@/components/library/save-alpha-dialog";
import { BatchSummary, BatchSwitcher, CompareBatchButton, ResultBody, STATUS_DOT } from "@/components/simulation/result-view";
import { RunErrorNotice } from "@/components/simulation/run-error";
import { SimulationSettingsForm } from "@/components/simulation/settings-form";
import { ExprText } from "@/components/ui/expr-text";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger, Tip } from "@/components/ui/overlays";
import { Badge, EmptyState, Kbd, Notice, SkeletonRows, Spinner } from "@/components/ui/primitives";
import { apiFetch, describeError } from "@/lib/api/client";
import { useLanguage, useSimulation, useSimulationGroup, useSimulations, useValidation } from "@/lib/api/queries";
import type { AlphaDetail, SimulationOut, SubmitOut } from "@/lib/api/types";
import { EXAMPLES } from "@/lib/examples";
import { fmtDateTime } from "@/lib/format";
import { summarizeSettings } from "@/lib/simulation/settings";
import { useRunSimulation } from "@/lib/simulation/use-run-simulation";
import { useDebounced } from "@/lib/hooks/use-debounced";
import { cn } from "@/lib/utils";

const ExpressionEditor = dynamic(() => import("@/components/editor/expression-editor").then((m) => m.ExpressionEditor), {
  ssr: false,
  loading: () => <div className="surface-dark h-[200px] animate-pulse bg-bg" />,
});

const DRAFT_KEY = "qc-studio:draft";
const REFERENCE_KEY = "qc-studio:reference-open";

function subscribeStorage(onChange: () => void) {
  window.addEventListener("storage", onChange);
  return () => window.removeEventListener("storage", onChange);
}
const readDraft = () => window.localStorage.getItem(DRAFT_KEY);

type DockTab = "results" | "problems" | "runs";
interface Batch {
  groupId: string | null;
  ids: string[];
}

/* ── Results dock ───────────────────────────────────────────────────────── */

function DockResults({ batch, selected, onSelect }: { batch: Batch; selected: string; onSelect: (id: string) => void }) {
  const sim = useSimulation(selected);
  const [poll, setPoll] = useState(true);
  const group = useSimulationGroup(batch.groupId, poll);
  const siblings = (group.data?.items ?? []).slice().sort((a, b) => a.universe.localeCompare(b.universe, "en", { numeric: true }));
  const allDone = siblings.length > 0 && siblings.every((s) => s.status === "completed" || s.status === "failed");
  useEffect(() => {
    // Stop polling the batch once every universe has finished.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setPoll(!allDone);
  }, [allDone]);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {siblings.length > 1 ? (
          <BatchSwitcher siblings={siblings} currentId={selected} onSelect={onSelect} />
        ) : (
          <span className="text-xs text-muted">{sim.data ? `${sim.data.universe} · ${sim.data.start} → ${sim.data.end} · ${sim.data.cost_bps} bps` : ""}</span>
        )}
        <div className="flex items-center gap-2">
          {siblings.length > 1 && <BatchSummary siblings={siblings} />}
          <CompareBatchButton groupId={batch.groupId} siblings={siblings} />
          <Button asChild size="sm" variant="ghost">
            <Link href={`/simulations/${selected}`}>
              <ExternalLink /> Full report
            </Link>
          </Button>
        </div>
      </div>
      {sim.isPending ? (
        <SkeletonRows rows={3} />
      ) : sim.isError || !sim.data ? (
        <Notice tone="error" title="Could not load the simulation">
          {describeError(sim.error)}
        </Notice>
      ) : (
        <ResultBody sim={sim.data} chartHeight={300} compact />
      )}
    </div>
  );
}

function DockRuns({ alphaId, onOpen, onUse }: { alphaId?: string; onOpen: (s: SimulationOut) => void; onUse: (expr: string) => void }) {
  const runs = useSimulations({ alpha_id: alphaId, limit: 12 });
  if (runs.isPending) return <SkeletonRows rows={4} />;
  if (runs.isError) return <Notice tone="error" title="Could not load your runs">{describeError(runs.error)}</Notice>;
  const items = runs.data.items;
  if (!items.length) {
    return (
      <EmptyState icon={History} title="No runs yet">
        {alphaId ? "Runs of this alpha appear here." : "Your recent simulations appear here."}
      </EmptyState>
    );
  }
  return (
    <ul className="divide-y divide-line rounded-md border border-line">
      {items.map((s) => (
        <li key={s.id} className="group flex items-center gap-3 px-3 py-2 text-xs hover:bg-panel-2">
          <button type="button" onClick={() => onOpen(s)} className="flex min-w-0 flex-1 items-center gap-3 text-left">
            <span className={cn("size-1.5 shrink-0 rounded-full", STATUS_DOT[s.status])} aria-label={s.status} />
            <span className="w-11 shrink-0 font-medium text-fg-strong">{s.universe}</span>
            <ExprText expression={s.expression} className="min-w-0 flex-1 truncate" />
            <span className={cn("num w-14 shrink-0 text-right", s.sharpe == null ? "text-faint" : s.sharpe >= 0 ? "text-pos" : "text-neg")}>
              {s.sharpe == null ? "—" : s.sharpe.toFixed(2)}
            </span>
            <span className="hidden w-32 shrink-0 text-right text-2xs text-faint md:inline">{fmtDateTime(s.created_at)}</span>
          </button>
          <Tip content="Load this expression into the editor">
            <Button size="icon-sm" variant="ghost" aria-label="Use expression" onClick={() => onUse(s.expression)}>
              <Copy />
            </Button>
          </Tip>
        </li>
      ))}
    </ul>
  );
}

/* ── Starter (empty editor) ─────────────────────────────────────────────── */

function Starter({ onPick }: { onPick: (expr: string) => void }) {
  return (
    <div className="rounded-lg border border-dashed border-line-strong bg-panel/60 p-4">
      <div className="mb-3 flex items-center gap-2 text-xs font-medium text-fg-strong">
        <Sparkles className="size-4 text-accent" /> Start from an example
      </div>
      <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {EXAMPLES.map((e) => (
          <button
            key={e.name}
            type="button"
            onClick={() => onPick(e.expression)}
            className="group rounded-md border border-line bg-panel-2/60 p-2.5 text-left transition-colors hover:border-accent/50 hover:bg-panel-2"
          >
            <div className="text-xs font-medium text-fg-strong group-hover:text-accent-strong">{e.name}</div>
            <div className="mt-0.5 line-clamp-2 text-2xs text-muted">{e.idea}</div>
          </button>
        ))}
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-1.5 text-2xs text-muted">
        <span className="flex items-center gap-1.5">
          <Kbd>Ctrl</Kbd>
          <Kbd>Space</Kbd> suggestions
        </span>
        <span>Hover a name for its documentation</span>
        <span className="flex items-center gap-1.5">
          <Kbd>Ctrl</Kbd>
          <Kbd>↵</Kbd> run
        </span>
        <Link href="/docs/language" className="text-accent hover:underline">
          Expression language guide →
        </Link>
      </div>
    </div>
  );
}

/* ── Workspace ──────────────────────────────────────────────────────────── */

export function EditorWorkspace({
  initialExpression,
  signedIn,
  alpha,
}: {
  initialExpression: string | null;
  signedIn: boolean;
  /** Saved alpha being edited (from `?alpha=`); saving appends a version. */
  alpha?: AlphaDetail;
}) {
  const router = useRouter();
  const queryClient = useQueryClient();
  const [saveOpen, setSaveOpen] = useState(false);
  const [expression, setExpression] = useState(initialExpression ?? "");
  const editorRef = useRef<ExpressionEditorHandle>(null);
  const runRef = useRef<(() => void) | null>(null);
  const language = useLanguage();
  const debounced = useDebounced(expression, 350);
  const validation = useValidation(debounced);
  const [tab, setTab] = useState<DockTab>("results");
  const [batch, setBatch] = useState<Batch | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [referenceOpen, setReferenceOpen] = useState(true);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (window.localStorage.getItem(REFERENCE_KEY) === "0") setReferenceOpen(false);
  }, []);
  const toggleReference = () =>
    setReferenceOpen((o) => {
      window.localStorage.setItem(REFERENCE_KEY, o ? "0" : "1");
      return !o;
    });

  // The last local draft (read without SSR mismatch); offered for restore when the editor starts empty.
  const savedDraft = useSyncExternalStore(subscribeStorage, readDraft, () => null);
  const [draftDismissed, setDraftDismissed] = useState(false);
  const offerDraft = initialExpression === null && !alpha && !draftDismissed && !expression && !!savedDraft;
  useEffect(() => {
    if (expression) window.localStorage.setItem(DRAFT_KEY, expression);
  }, [expression]);

  // Result for exactly the text in the editor (not a stale placeholder from the previous text).
  const fresh = debounced === expression && !validation.isPlaceholderData;
  const current = fresh ? validation.data : undefined;
  const checking = !!expression.trim() && (!fresh || validation.isFetching);
  const errorCount = current?.diagnostics.filter((d) => d.severity === "error").length ?? 0;
  const canRun = !!current?.valid;

  const latest = alpha?.latest_version;
  const matchesSaved = !!latest && current?.canonical === latest.expression;
  const saveVersion = useMutation({
    mutationFn: () => apiFetch<AlphaDetail>(`alphas/${alpha!.id}/versions`, { method: "POST", body: { expression } }),
    onSuccess: (a) => {
      queryClient.setQueryData(["alphas", "detail", a.id], a);
      queryClient.invalidateQueries({ queryKey: ["alphas", "list"] });
      toast.success(`Saved ${a.name} v${a.latest_version.version}`);
    },
    onError: (err) => toast.error("Could not save the version", { description: describeError(err) }),
  });

  const sim = useRunSimulation({
    expression,
    alphaVersionId: matchesSaved ? latest?.id : undefined,
    onSubmitted: (out: SubmitOut) => {
      setBatch({ groupId: out.group_id, ids: out.simulations.map((s) => s.id) });
      setSelected(out.simulations[0].id);
      setTab("results");
      const n = out.simulations.length;
      toast(n > 1 ? `Queued ${n} simulations` : `Queued ${out.simulations[0].universe}`, {
        description: "Results appear below as soon as they finish.",
      });
    },
  });
  const summary = summarizeSettings(sim.form, sim.dataset?.presets);
  const settingsInvalid = Object.keys(sim.errors).length > 0;

  const run = () => {
    if (!sim.run()) {
      setSettingsOpen(true);
    }
  };
  useEffect(() => {
    runRef.current = signedIn && canRun && !sim.submit.isPending ? run : null;
  });

  const format = useCallback(async () => {
    try {
      const out = await apiFetch<{ canonical: string; pretty: string }>("expressions/format", { method: "POST", body: { expression } });
      setExpression(out.pretty);
    } catch (err) {
      toast.error("Cannot format", { description: describeError(err) });
    }
  }, [expression]);

  const copy = () => {
    if (!current?.canonical) return;
    void navigator.clipboard.writeText(current.canonical);
    toast.success("Canonical expression copied");
  };

  const n = sim.form.universes.length;
  const runLabel = n > 1 ? `Run on ${n} universes` : "Run simulation";

  return (
    <div className={cn("grid gap-4", referenceOpen && "xl:grid-cols-[minmax(0,1fr)_320px]")}>
      <div className="min-w-0 space-y-4">
        {/* Console: toolbar + editor on the dark technical surface */}
        <div className="surface-dark overflow-hidden rounded-lg bg-panel shadow-card">
        <div className="flex flex-wrap items-center gap-1.5 border-b border-line px-3 py-2 md:flex-nowrap">
          <div className="mr-auto flex min-w-0 items-center gap-2">
            {alpha ? (
              <>
                <Link href={`/library/${alpha.id}`} className="truncate text-sm font-semibold text-fg-strong hover:text-accent-strong">
                  {alpha.name}
                </Link>
                {latest && (
                  <Badge tone={matchesSaved ? "lavender" : "warn"}>{matchesSaved ? `v${latest.version}` : `edited · v${latest.version}`}</Badge>
                )}
              </>
            ) : (
              <span className="text-sm font-semibold text-fg-strong">Untitled alpha</span>
            )}
            <span className="hidden items-center gap-1.5 text-2xs text-muted sm:flex">
              {checking ? (
                <>
                  <Spinner className="size-3" /> checking
                </>
              ) : current ? (
                current.valid ? (
                  <span className="text-pos">● valid</span>
                ) : (
                  <button type="button" className="text-neg hover:underline" onClick={() => setTab("problems")}>
                    ● {errorCount} problem{errorCount === 1 ? "" : "s"}
                  </button>
                )
              ) : null}
            </span>
          </div>

          <Tip content="Rewrite in canonical form">
            <Button size="sm" variant="ghost" onClick={format} disabled={!expression.trim()} aria-label="Format">
              <WandSparkles /> <span className="hidden 2xl:inline">Format</span>
            </Button>
          </Tip>
          <Tip content="Copy the canonical expression">
            <Button size="sm" variant="ghost" onClick={copy} disabled={!current?.canonical} aria-label="Copy canonical expression">
              <Copy /> <span className="hidden 2xl:inline">Copy</span>
            </Button>
          </Tip>
          {signedIn &&
            (alpha ? (
              <Tip content={matchesSaved ? "Matches the latest saved version" : "Save the expression as a new version"}>
                <Button size="sm" variant="ghost" disabled={!canRun || matchesSaved || saveVersion.isPending} onClick={() => saveVersion.mutate()} aria-label="Save version">
                  <Save /> <span className="hidden 2xl:inline">{saveVersion.isPending ? "Saving…" : "Save version"}</span>
                </Button>
              </Tip>
            ) : (
              <Tip content="Save to your alpha library">
                <Button size="sm" variant="ghost" disabled={!canRun} onClick={() => setSaveOpen(true)} aria-label="Save to library">
                  <Save /> <span className="hidden 2xl:inline">Save</span>
                </Button>
              </Tip>
            ))}
          <Tip content={referenceOpen ? "Hide the reference" : "Show operators and datafields"}>
            <Button size="sm" variant="ghost" onClick={toggleReference} aria-pressed={referenceOpen} aria-label="Reference panel" className="hidden xl:inline-flex">
              <BookOpen />
            </Button>
          </Tip>

          <div className="mx-1 hidden h-5 w-px bg-line-strong sm:block" />

          <Popover open={settingsOpen} onOpenChange={setSettingsOpen}>
            <PopoverTrigger asChild>
              <button
                type="button"
                aria-label="Simulation settings"
                className={cn(
                  "flex h-8 min-w-0 items-center gap-2 rounded-md border px-2.5 text-xs transition-colors hover:bg-panel-2 md:w-[17rem]",
                  settingsInvalid ? "border-neg/60 text-neg" : "border-line-strong text-fg",
                )}
              >
                <SlidersHorizontal className="size-3.5 shrink-0 text-muted" />
                <span className="min-w-0 flex-1 truncate text-left">
                  <span className="font-medium">{summary.universes}</span>
                  <span className="hidden text-muted md:inline"> · {summary.period} · {summary.cost}</span>
                </span>
                <ChevronDown className="size-3.5 shrink-0 text-muted" />
              </button>
            </PopoverTrigger>
            <PopoverContent className="w-[360px]" align="end" collisionPadding={12}>
              <div className="mb-3 text-xs font-semibold text-fg-strong">Simulation settings</div>
              <SimulationSettingsForm value={sim.form} onChange={sim.update} errors={sim.errors} dataset={sim.dataset} disabled={sim.submit.isPending} />
            </PopoverContent>
          </Popover>

          {signedIn ? (
            <Tip content={canRun ? <span className="flex items-center gap-1">Run <Kbd>Ctrl</Kbd><Kbd>↵</Kbd></span> : "Fix the expression first"}>
              <span>
                <Button variant="primary" onClick={run} disabled={!canRun || sim.submit.isPending} className="w-[6.5rem]" aria-label={runLabel}>
                  {sim.submit.isPending ? <Spinner className="text-accent-ink" /> : <Play className="fill-current" />}
                  Run
                  {n > 1 && <span className="rounded-sm bg-accent-ink/15 px-1 text-2xs">×{n}</span>}
                </Button>
              </span>
            </Tip>
          ) : (
            <Button asChild variant="primary">
              <Link href={`/signin?callbackUrl=${encodeURIComponent(`/editor?expr=${encodeURIComponent(expression)}`)}`}>
                <LogIn /> Sign in to run
              </Link>
            </Button>
          )}
        </div>

          <ExpressionEditor
            ref={editorRef}
            value={expression}
            onChange={setExpression}
            onRun={() => runRef.current?.()}
            index={language.index}
            diagnostics={current?.diagnostics ?? []}
            height={expression.split("\n").length > 6 ? 320 : 200}
          />
        </div>

        <div className="space-y-2 empty:hidden">
          {offerDraft && (
            <div className="flex items-center justify-between gap-2 rounded-md border border-line-strong bg-panel-2 px-3 py-2 text-xs animate-fade-in">
              <span className="min-w-0 truncate text-muted">
                Restore your last draft? <code className="num text-fg">{savedDraft}</code>
              </span>
              <span className="flex shrink-0 gap-1">
                <Button size="sm" variant="primary" onClick={() => setExpression(savedDraft ?? "")}>
                  Restore
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setDraftDismissed(true)}>
                  Dismiss
                </Button>
              </span>
            </div>
          )}
          {alpha && latest && !matchesSaved && current?.valid && (
            <p className="text-2xs text-muted">Runs are linked to “{alpha.name}” only when the expression matches a saved version.</p>
          )}
          {!signedIn && (
            <p className="text-2xs text-muted">
              Writing and validating are open to everyone.{" "}
              <Link className="text-accent hover:underline" href="/signin">
                Sign in with Google
              </Link>{" "}
              to run simulations and save alphas.
            </p>
          )}
          {sim.submit.error && <RunErrorNotice error={sim.submit.error} />}
          {language.isError && (
            <Notice tone="error" title="Language reference unavailable">
              {describeError(language.error)}
            </Notice>
          )}
        </div>

        {!expression.trim() && <Starter onPick={(e) => setExpression(e)} />}

        {/* Dock */}
        <Tabs.Root value={tab} onValueChange={(v) => setTab(v as DockTab)} className="rounded-lg border border-line bg-panel shadow-card">
          <Tabs.List className="flex items-center gap-1 border-b border-line px-2" aria-label="Workspace panels">
            {(
              [
                ["results", "Results", LineChart, null],
                ["problems", "Problems", CircleAlert, errorCount || null],
                ...(signedIn ? ([["runs", "Runs", History, null]] as const) : []),
              ] as const
            ).map(([value, label, Icon, count]) => (
              <Tabs.Trigger
                key={value}
                value={value}
                className="relative -mb-px flex h-10 items-center gap-1.5 border-b-2 border-transparent px-2.5 text-xs text-muted transition-colors hover:text-fg data-[state=active]:border-accent data-[state=active]:text-fg-strong"
              >
                <Icon className="size-3.5" />
                {label}
                {count ? <Badge tone="neg" className="h-4 px-1.5">{count}</Badge> : null}
              </Tabs.Trigger>
            ))}
          </Tabs.List>
          <Tabs.Content value="results" className="p-3.5 focus:outline-none">
            {batch && selected ? (
              <DockResults batch={batch} selected={selected} onSelect={setSelected} />
            ) : (
              <EmptyState icon={Play} title="Run the expression to see results here">
                {signedIn ? (
                  <span className="inline-flex flex-wrap items-center justify-center gap-1">
                    Choose universes and a period in <b className="text-fg">settings</b>, then press <b className="text-fg">Run</b> or <Kbd>Ctrl</Kbd>
                    <Kbd>↵</Kbd>. Metrics and the equity curve appear in place.
                  </span>
                ) : (
                  "Sign in with Google to run simulations on QuantCard's dataset."
                )}
              </EmptyState>
            )}
          </Tabs.Content>
          <Tabs.Content value="problems" className="p-3.5 focus:outline-none">
            <ValidationPanel expression={expression} result={validation.data} fetching={validation.isFetching || debounced !== expression} error={validation.error} />
          </Tabs.Content>
          {signedIn && (
            <Tabs.Content value="runs" className="p-3.5 focus:outline-none">
              <DockRuns
                alphaId={alpha?.id}
                onOpen={(s) => {
                  setBatch({ groupId: s.group_id, ids: [s.id] });
                  setSelected(s.id);
                  setTab("results");
                }}
                onUse={(e) => {
                  setExpression(e);
                  editorRef.current?.focus();
                }}
              />
            </Tabs.Content>
          )}
        </Tabs.Root>

        <p className="flex items-center gap-1.5 text-2xs text-faint">
          <Lightbulb className="size-3.5" /> Bare field names mean the hourly <code className="num">:last</code> value; positions are demeaned and
          traded with a one-bar lag.
        </p>
      </div>

      {referenceOpen && (
        <ReferencePanel
          className="hidden xl:sticky xl:top-[4.5rem] xl:flex xl:h-[calc(100vh-6rem)]"
          index={language.index}
          loading={language.isPending}
          onInsert={(text) => editorRef.current?.insert(text)}
        />
      )}

      <SaveAlphaDialog
        open={saveOpen}
        onOpenChange={setSaveOpen}
        expression={current?.canonical ?? expression}
        onSaved={(a) => {
          setSaveOpen(false);
          toast.success(`Saved “${a.name}” to your library`);
          router.replace(`/editor?alpha=${a.id}`);
        }}
      />
    </div>
  );
}
