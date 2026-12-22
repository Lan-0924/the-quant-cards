/** API contract types (mirror backend/studio pydantic schemas). */

export interface ServiceStatusOut {
  accepting_jobs: boolean;
  code: string | null;
  reason: string | null;
  retry_after_s: number | null;
  queue_depth: number;
  max_queue: number;
  running: number;
  worker_slots: number;
  jobs_today: number;
  daily_job_limit: number;
}

export interface QuotaUsage {
  running: number;
  queued: number;
  today: number;
  max_running: number;
  max_queued: number;
  daily_limit: number;
}

export interface UserOut {
  id: string;
  email: string;
  name: string | null;
  provider: string;
  created_at: string;
}

export interface MeOut {
  user: UserOut;
  quota: QuotaUsage;
}

// --- registry / language --------------------------------------------------------------------

export interface LanguageParam {
  name: string;
  type: "int" | "float";
  required: boolean;
  default: number | null;
}

export interface LanguageOperator {
  name: string;
  category: string;
  category_label: string;
  syntax: string;
  summary: string;
  arity: number;
  returns_boolean: boolean;
  params: LanguageParam[];
  operands: string[];
}

export interface LanguageDatafield {
  name: string;
  category: string;
  description: string;
  unit: string;
  available_aggregations: string[];
}

export interface LanguageBundle {
  operators: LanguageOperator[];
  datafields: LanguageDatafield[];
  aggregations: Record<string, string>;
}

export interface OperatorSummary {
  name: string;
  category: string;
  category_label: string;
  syntax: string;
  summary: string;
  arity: number;
  returns_boolean: boolean;
  params: string[];
}

export interface OperatorDoc extends Omit<OperatorSummary, "params"> {
  axis: string;
  axis_label: string;
  requires_window: boolean;
  sign_behavior: string;
  details: string;
  operands: { name: string; accepts_scalar: boolean; description: string }[];
  parameters: {
    name: string;
    type: string;
    required: boolean;
    default: number | null;
    default_label: string | null;
    description: string;
  }[];
  sections: { title: string; body: string }[];
  examples: string[];
  source: string;
  params: string[];
}

export interface DatafieldSummary {
  name: string;
  category: string;
  category_label: string;
  description: string;
  unit: string;
  aggregations: string[];
  available_aggregations: string[];
}

export interface DatafieldDoc extends DatafieldSummary {
  formula: string;
  inputs: string[];
  notes: string | null;
  aggregation_semantics: Record<string, string>;
  computation_note: string;
  eps: string;
  source: string;
  examples: string[];
}

// --- expressions -----------------------------------------------------------------------------

export interface Diagnostic {
  severity: "error" | "warning" | "info";
  code: string;
  message: string;
  span?: [number, number] | null;
}

export interface ValidationOut {
  valid: boolean;
  canonical: string | null;
  pretty: string | null;
  alpha_id: string | null;
  diagnostics: Diagnostic[];
  depth: number | null;
  node_count: number | null;
  lookback: number | null;
  datafields: string[];
  operators: string[];
  returns_boolean: boolean;
}

// --- datasets --------------------------------------------------------------------------------

export interface UniverseInfo {
  id: string;
  entry_rank: number;
  exit_rank: number;
  symbols_ever?: number;
  min_members?: number;
  max_members?: number;
  first_month?: string;
  last_month?: string;
  monthly?: { month: string; members: number }[];
}

export interface DatasetSummary {
  id: string;
  name: string;
  market: string;
  frequency: string;
  timezone: string;
  bar_convention: string;
  coverage_start: string;
  coverage_end: string;
  presets: Record<string, { start: string; end: string }>;
  available: boolean;
  synthetic: boolean;
  n_datafields: number;
  n_field_aggregations: number;
  methodology: Record<string, string | number>;
  universe_method: Record<string, string | number>;
  universes: UniverseInfo[];
}

// --- simulations -----------------------------------------------------------------------------

export type SimulationStatus = "pending" | "running" | "completed" | "failed";

export interface SimulationSettingsIn {
  dataset?: string;
  universes: string[];
  start: string;
  end: string;
  cost_bps: number;
}

export interface SimulationOut {
  id: string;
  group_id: string | null;
  status: SimulationStatus;
  expression: string;
  expression_id: string | null;
  label: string | null;
  alpha_id: string | null;
  alpha_version_id: string | null;
  universe: string;
  start: string;
  end: string;
  cost_bps: number;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error_code: string | null;
  error_message: string | null;
  sharpe: number | null;
  turnover: number | null;
  fitness: number | null;
  max_drawdown: number | null;
  periods: number | null;
  n_symbols: number | null;
  first_bar: string | null;
  last_bar: string | null;
  queue_position: number | null;
}

export interface SimulationDetail extends SimulationOut {
  settings: Record<string, unknown>;
  methodology: Record<string, string | number>;
  data_fingerprint: string | null;
  code_commit: string | null;
  studio_version: string | null;
}

export interface SimulationList {
  items: SimulationOut[];
  total: number;
}

export interface SubmitOut {
  group_id: string;
  canonical: string;
  simulations: SimulationOut[];
}

export interface SeriesOut {
  simulation_id: string;
  resolution: "1h" | "1d";
  t: number[];
  equity: number[];
  notes: string[];
}

// --- alpha library ---------------------------------------------------------------------------

export interface AlphaVersionOut {
  id: string;
  version: number;
  expression: string;
  note: string;
  created_at: string;
}

export interface AlphaResultSummary {
  simulation_id: string;
  universe: string;
  start: string;
  end: string;
  cost_bps: number;
  sharpe: number | null;
  turnover: number | null;
  fitness: number | null;
  max_drawdown: number | null;
  finished_at: string | null;
}

export interface AlphaOut {
  id: string;
  name: string;
  hypothesis: string;
  created_at: string;
  updated_at: string;
  latest_version: AlphaVersionOut;
  n_versions: number;
  n_simulations: number;
  last_result: AlphaResultSummary | null;
}

export interface AlphaDetail extends AlphaOut {
  versions: AlphaVersionOut[];
}

export interface AlphaList {
  items: AlphaOut[];
  total: number;
}

// --- comparisons -----------------------------------------------------------------------------

export interface ComparisonOut {
  resolution: "1h" | "1d";
  items: { simulation: SimulationOut; series: { t: number[]; equity: number[] } }[];
}
