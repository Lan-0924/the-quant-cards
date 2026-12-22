/**
 * Editor intelligence for the QuantCard expression language, independent of Monaco so it can
 * be unit-tested. Everything is driven by the backend language bundle (`GET registry/language`);
 * no operator or datafield names are hard-coded here.
 */
import type { LanguageBundle, LanguageDatafield, LanguageOperator } from "@/lib/api/types";

export const LANGUAGE_ID = "quantcard";

export interface LanguageIndex {
  bundle: LanguageBundle;
  operators: Map<string, LanguageOperator>;
  datafields: Map<string, LanguageDatafield>;
}

export function indexLanguage(bundle: LanguageBundle): LanguageIndex {
  return {
    bundle,
    operators: new Map(bundle.operators.map((o) => [o.name, o])),
    datafields: new Map(bundle.datafields.map((d) => [d.name, d])),
  };
}

const IDENT = /[A-Za-z_][A-Za-z0-9_]*/;

export interface EnclosingCall {
  name: string;
  /** Index of the argument slot the cursor is in (inputs and parameters counted together). */
  argIndex: number;
  /** Names of parameters already written in this call. */
  usedParams: string[];
}

/** Innermost operator call containing `offset` (cursor between the parentheses), or null. */
export function findEnclosingCall(text: string, offset: number): EnclosingCall | null {
  let depth = 0;
  let commas = 0;
  for (let i = offset - 1; i >= 0; i--) {
    const ch = text[i];
    if (ch === ")") depth++;
    else if (ch === "(") {
      if (depth === 0) {
        const before = text.slice(0, i).match(/([A-Za-z_][A-Za-z0-9_]*)\s*$/);
        if (!before) return null;
        const close = matchingClose(text, i);
        const inside = text.slice(i + 1, close === -1 ? text.length : close);
        return { name: before[1], argIndex: commas, usedParams: topLevelParamNames(inside) };
      }
      depth--;
    } else if (ch === "," && depth === 0) commas++;
  }
  return null;
}

function matchingClose(text: string, open: number): number {
  let depth = 0;
  for (let i = open; i < text.length; i++) {
    if (text[i] === "(") depth++;
    else if (text[i] === ")") {
      depth--;
      if (depth === 0) return i;
    }
  }
  return -1;
}

function topLevelParamNames(inside: string): string[] {
  const names: string[] = [];
  let depth = 0;
  let start = 0;
  const parts: string[] = [];
  for (let i = 0; i <= inside.length; i++) {
    const ch = inside[i];
    if (ch === "(") depth++;
    else if (ch === ")") depth--;
    if ((ch === "," && depth === 0) || i === inside.length) {
      parts.push(inside.slice(start, i));
      start = i + 1;
    }
  }
  for (const part of parts) {
    const m = part.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=/);
    if (m) names.push(m[1]);
  }
  return names;
}

export type CompletionContext =
  | { kind: "aggregation"; field: string; prefix: string }
  | { kind: "value"; prefix: string; call: EnclosingCall | null }
  | { kind: "none" };

/** Decide what to suggest from the text before the cursor. */
export function completionContext(text: string, offset: number): CompletionContext {
  const before = text.slice(0, offset);
  const agg = before.match(/([A-Za-z_][A-Za-z0-9_]*):([A-Za-z_]*)$/);
  if (agg) return { kind: "aggregation", field: agg[1], prefix: agg[2] };
  // Right after "name=" a number is expected; do not suggest names.
  if (/[A-Za-z_][A-Za-z0-9_]*\s*=\s*-?[0-9.]*$/.test(before)) return { kind: "none" };
  if (/[0-9.]$/.test(before) && !/[A-Za-z_][A-Za-z0-9_]*$/.test(before)) return { kind: "none" };
  const prefix = before.match(/[A-Za-z_][A-Za-z0-9_]*$/)?.[0] ?? "";
  return { kind: "value", prefix, call: findEnclosingCall(text, offset - prefix.length) };
}

export interface CompletionSuggestion {
  label: string;
  kind: "operator" | "datafield" | "aggregation" | "parameter";
  insertText: string;
  /** Monaco snippet syntax when true. */
  snippet: boolean;
  detail: string;
  documentation: string;
  sortText: string;
}

function operatorSnippet(op: LanguageOperator): string {
  let n = 1;
  const parts = op.operands.map((name) => `\${${n++}:${name}}`);
  for (const p of op.params) {
    if (p.required) parts.push(`${p.name}=\${${n++}:${p.type === "int" ? "20" : "1.0"}}`);
  }
  return `${op.name}(${parts.join(", ")})`;
}

export function suggestions(index: LanguageIndex, ctx: CompletionContext): CompletionSuggestion[] {
  if (ctx.kind === "none") return [];
  if (ctx.kind === "aggregation") {
    const field = index.datafields.get(ctx.field);
    if (!field) return [];
    return field.available_aggregations.map((a, i) => ({
      label: a,
      kind: "aggregation",
      insertText: a,
      snippet: false,
      detail: `${ctx.field}:${a}`,
      documentation: index.bundle.aggregations[a] ?? "",
      sortText: `${a === "last" ? "0" : "1"}${String(i).padStart(2, "0")}`,
    }));
  }
  const out: CompletionSuggestion[] = [];
  const call = ctx.call ? index.operators.get(ctx.call.name) : undefined;
  if (call && ctx.call && ctx.call.argIndex >= call.arity) {
    for (const p of call.params) {
      if (ctx.call.usedParams.includes(p.name)) continue;
      out.push({
        label: `${p.name}=`,
        kind: "parameter",
        insertText: `${p.name}=`,
        snippet: false,
        detail: `${p.type}${p.required ? ", required" : ""}`,
        documentation: `Parameter of ${call.name}: ${call.syntax}`,
        sortText: `0${p.required ? "0" : "1"}${p.name}`,
      });
    }
  }
  for (const d of index.bundle.datafields) {
    if (d.available_aggregations.length === 0) continue;
    out.push({
      label: d.name,
      kind: "datafield",
      insertText: d.name,
      snippet: false,
      detail: `datafield · ${d.unit}`,
      documentation: d.description,
      sortText: `1${d.name}`,
    });
  }
  for (const o of index.bundle.operators) {
    out.push({
      label: o.name,
      kind: "operator",
      insertText: operatorSnippet(o),
      snippet: true,
      detail: o.syntax,
      documentation: o.summary,
      sortText: `2${o.name}`,
    });
  }
  const p = ctx.prefix.toLowerCase();
  return p ? out.filter((s) => s.label.toLowerCase().startsWith(p) || s.label.toLowerCase().includes(p)) : out;
}

export interface HoverInfo {
  range: [number, number];
  markdown: string;
}

/** Hover documentation for the identifier (or `field:agg`) at `offset`. */
export function hoverAt(index: LanguageIndex, text: string, offset: number): HoverInfo | null {
  const isWord = (c: string | undefined) => !!c && /[A-Za-z0-9_]/.test(c);
  let start = offset;
  let end = offset;
  while (start > 0 && isWord(text[start - 1])) start--;
  while (end < text.length && isWord(text[end])) end++;
  if (start === end) return null;
  const word = text.slice(start, end);
  if (!IDENT.test(word) || /^[0-9]/.test(word)) return null;

  // Aggregation part of field:agg
  if (text[start - 1] === ":") {
    let fs = start - 1;
    while (fs > 0 && isWord(text[fs - 1])) fs--;
    const fieldName = text.slice(fs, start - 1);
    const meaning = index.bundle.aggregations[word];
    if (index.datafields.has(fieldName) && meaning) {
      return { range: [fs, end], markdown: `**${fieldName}:${word}**\n\n${meaning}` };
    }
    return null;
  }

  const op = index.operators.get(word);
  if (op && text.slice(end).trimStart().startsWith("(")) {
    const params = op.params.length
      ? `\n\nParameters: ${op.params.map((p) => `\`${p.name}\` (${p.type}${p.required ? ", required" : ""})`).join(", ")}`
      : "";
    return {
      range: [start, end],
      markdown: `**${op.name}** · ${op.category_label}${op.returns_boolean ? " · returns 1/0" : ""}\n\n\`${op.syntax}\`\n\n${op.summary}${params}`,
    };
  }
  const field = index.datafields.get(word);
  if (field) {
    let aggEnd = end;
    let agg = "last";
    if (text[end] === ":") {
      const m = text.slice(end + 1).match(/^[A-Za-z_][A-Za-z0-9_]*/);
      if (m) {
        agg = m[0];
        aggEnd = end + 1 + m[0].length;
      }
    }
    return {
      range: [start, aggEnd],
      markdown: `**${field.name}:${agg}** · datafield\n\n${field.description}\n\nUnit: ${field.unit}\n\nAggregations: ${field.available_aggregations.map((a) => `\`${a}\``).join(" ")}`,
    };
  }
  if (op) return { range: [start, end], markdown: `**${op.name}**\n\n\`${op.syntax}\`\n\n${op.summary}` };
  return null;
}

/** Monaco-style (1-based) line/column for a character offset. */
export function offsetToPosition(text: string, offset: number): { lineNumber: number; column: number } {
  const clamped = Math.max(0, Math.min(offset, text.length));
  let line = 1;
  let lastBreak = -1;
  for (let i = 0; i < clamped; i++) {
    if (text[i] === "\n") {
      line++;
      lastBreak = i;
    }
  }
  return { lineNumber: line, column: clamped - lastBreak };
}

export interface MarkerData {
  severity: "error" | "warning" | "info";
  message: string;
  startLineNumber: number;
  startColumn: number;
  endLineNumber: number;
  endColumn: number;
  code: string;
}

export function diagnosticsToMarkers(
  text: string,
  diagnostics: { severity: "error" | "warning" | "info"; code: string; message: string; span?: [number, number] | null }[],
): MarkerData[] {
  return diagnostics.map((d) => {
    let [s, e] = d.span ?? [0, text.length];
    if (e <= s) e = Math.min(text.length, s + 1);
    if (e <= s && s > 0) s -= 1;
    const a = offsetToPosition(text, s);
    const b = offsetToPosition(text, e);
    return {
      severity: d.severity,
      message: d.message,
      code: d.code,
      startLineNumber: a.lineNumber,
      startColumn: a.column,
      endLineNumber: b.lineNumber,
      endColumn: b.column,
    };
  });
}
