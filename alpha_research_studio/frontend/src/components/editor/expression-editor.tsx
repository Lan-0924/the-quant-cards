"use client";

import Editor, { loader, type Monaco, type OnMount } from "@monaco-editor/react";
import type { editor as MonacoEditor, IDisposable, IPosition, languages } from "monaco-editor";
import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";

import type { Diagnostic } from "@/lib/api/types";
import {
  LANGUAGE_ID,
  completionContext,
  diagnosticsToMarkers,
  hoverAt,
  suggestions,
  type LanguageIndex,
} from "@/lib/editor/language";
import { bare, DARK as COLORS } from "@/lib/theme";

// Monaco is served from this site (public/monaco, copied from node_modules at build time).
loader.config({ paths: { vs: "/monaco/vs" } });

const THEME = "quantcard-dark";

/** Monaco measures glyphs itself, so it needs the real (next/font-generated) family name, not a CSS variable. */
function monoFontFamily(): string {
  const loaded = typeof window === "undefined" ? "" : getComputedStyle(document.documentElement).getPropertyValue("--font-jetbrains").trim();
  return `${loaded ? `${loaded}, ` : ""}ui-monospace, "SFMono-Regular", "Cascadia Code", Menlo, Consolas, monospace`;
}

/** The language registration reads the latest index through this ref. */
const current: { index: LanguageIndex | null } = { index: null };
let registered: IDisposable[] | null = null;

function register(monaco: Monaco) {
  if (registered) return;
  monaco.languages.register({ id: LANGUAGE_ID });
  monaco.languages.setLanguageConfiguration(LANGUAGE_ID, {
    brackets: [["(", ")"]],
    autoClosingPairs: [{ open: "(", close: ")" }],
    surroundingPairs: [{ open: "(", close: ")" }],
    wordPattern: /[A-Za-z_][A-Za-z0-9_]*/,
  });
  monaco.editor.defineTheme(THEME, {
    base: "vs-dark",
    inherit: true,
    rules: [
      { token: "operator.qc", foreground: bare(COLORS["syn-operator"]) },
      { token: "field.qc", foreground: bare(COLORS["syn-field"]) },
      { token: "aggregation.qc", foreground: bare(COLORS["syn-aggregation"]) },
      { token: "parameter.qc", foreground: bare(COLORS["syn-parameter"]) },
      { token: "number.qc", foreground: bare(COLORS["syn-number"]) },
      { token: "invalid.qc", foreground: bare(COLORS.neg) },
      { token: "identifier.qc", foreground: bare(COLORS.fg) },
    ],
    colors: {
      "editor.background": COLORS.bg,
      "editor.lineHighlightBackground": COLORS.panel,
      "editor.lineHighlightBorder": COLORS.panel,
      "editorLineNumber.foreground": COLORS["line-strong"],
      "editorLineNumber.activeForeground": COLORS.muted,
      "editorCursor.foreground": COLORS.accent,
      "editor.selectionBackground": `${COLORS.accent}33`,
      "editorBracketMatch.background": COLORS["panel-3"],
      "editorBracketMatch.border": COLORS.accent,
      "editorWidget.background": COLORS["panel-2"],
      "editorWidget.border": COLORS["line-strong"],
      "editorSuggestWidget.background": COLORS["panel-2"],
      "editorSuggestWidget.border": COLORS["line-strong"],
      "editorSuggestWidget.selectedBackground": COLORS["panel-3"],
      "editorHoverWidget.background": COLORS["panel-2"],
      "editorHoverWidget.border": COLORS["line-strong"],
    },
  });

  const kindOf = (k: string): languages.CompletionItemKind => {
    const K = monaco.languages.CompletionItemKind;
    return k === "operator" ? K.Function : k === "datafield" ? K.Field : k === "aggregation" ? K.EnumMember : K.Property;
  };

  registered = [
    monaco.languages.registerCompletionItemProvider(LANGUAGE_ID, {
      triggerCharacters: [":", "(", ",", " "],
      provideCompletionItems(model: MonacoEditor.ITextModel, position: IPosition) {
        const index = current.index;
        if (!index) return { suggestions: [] };
        const text = model.getValue();
        const offset = model.getOffsetAt(position);
        const ctx = completionContext(text, offset);
        const word = model.getWordUntilPosition(position);
        const range = new monaco.Range(position.lineNumber, word.startColumn, position.lineNumber, word.endColumn);
        return {
          suggestions: suggestions(index, ctx).map((s) => ({
            label: s.label,
            kind: kindOf(s.kind),
            insertText: s.insertText,
            insertTextRules: s.snippet ? monaco.languages.CompletionItemInsertTextRule.InsertAsSnippet : undefined,
            detail: s.detail,
            documentation: s.documentation,
            sortText: s.sortText,
            range,
          })),
        };
      },
    }),
    monaco.languages.registerHoverProvider(LANGUAGE_ID, {
      provideHover(model: MonacoEditor.ITextModel, position: IPosition) {
        const index = current.index;
        if (!index) return null;
        const text = model.getValue();
        const info = hoverAt(index, text, model.getOffsetAt(position));
        if (!info) return null;
        const a = model.getPositionAt(info.range[0]);
        const b = model.getPositionAt(info.range[1]);
        return {
          range: new monaco.Range(a.lineNumber, a.column, b.lineNumber, b.column),
          contents: [{ value: info.markdown }],
        };
      },
    }),
  ];
}

function setTokenizer(monaco: Monaco, index: LanguageIndex) {
  monaco.languages.setMonarchTokensProvider(LANGUAGE_ID, {
    operators: index.bundle.operators.map((o) => o.name),
    fields: index.bundle.datafields.map((d) => d.name),
    tokenizer: {
      root: [
        [/[A-Za-z_][A-Za-z0-9_]*(?=\s*=)/, "parameter.qc"],
        [/(:)([A-Za-z_][A-Za-z0-9_]*)/, ["delimiter", "aggregation.qc"]],
        [
          /[A-Za-z_][A-Za-z0-9_]*/,
          { cases: { "@operators": "operator.qc", "@fields": "field.qc", "@default": "identifier.qc" } },
        ],
        [/-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/, "number.qc"],
        [/[(),=]/, "delimiter"],
        [/\s+/, "white"],
        [/[^\sA-Za-z0-9_(),=:.-]/, "invalid.qc"],
      ],
    },
  } as languages.IMonarchLanguage);
}

const SEVERITY = { error: 8, warning: 4, info: 2 } as const;

export interface ExpressionEditorHandle {
  insert: (text: string) => void;
  focus: () => void;
}

export const ExpressionEditor = forwardRef<
  ExpressionEditorHandle,
  {
    value: string;
    onChange: (value: string) => void;
    index: LanguageIndex | null;
    diagnostics: Diagnostic[];
    onRun?: () => void;
    height?: number | string;
    ariaLabel?: string;
  }
>(function ExpressionEditor({ value, onChange, index, diagnostics, onRun, height = 220, ariaLabel = "Alpha expression" }, ref) {
  const monacoRef = useRef<Monaco | null>(null);
  const editorRef = useRef<MonacoEditor.IStandaloneCodeEditor | null>(null);
  const onRunRef = useRef(onRun);
  onRunRef.current = onRun;

  useImperativeHandle(ref, () => ({
    insert(text: string) {
      const ed = editorRef.current;
      if (!ed) return;
      const sel = ed.getSelection();
      if (sel) ed.executeEdits("docs-insert", [{ range: sel, text, forceMoveMarkers: true }]);
      ed.focus();
    },
    focus() {
      editorRef.current?.focus();
    },
  }));

  useEffect(() => {
    current.index = index;
    if (index && monacoRef.current) setTokenizer(monacoRef.current, index);
  }, [index]);

  useEffect(() => {
    const monaco = monacoRef.current;
    const model = editorRef.current?.getModel();
    if (!monaco || !model) return;
    const markers = diagnosticsToMarkers(model.getValue(), diagnostics).map((m) => ({ ...m, severity: SEVERITY[m.severity] }));
    monaco.editor.setModelMarkers(model, "quantcard", markers);
  }, [diagnostics, value]);

  const handleMount: OnMount = (ed, monaco) => {
    monacoRef.current = monaco;
    editorRef.current = ed;
    register(monaco);
    if (current.index) setTokenizer(monaco, current.index);
    monaco.editor.setTheme(THEME);
    ed.addAction({
      id: "quantcard.run",
      label: "Run simulation",
      keybindings: [monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter],
      run: () => onRunRef.current?.(),
    });
  };

  return (
    <div className="surface-dark overflow-hidden bg-bg" data-testid="expression-editor">
      <Editor
        height={height}
        language={LANGUAGE_ID}
        theme={THEME}
        value={value}
        onChange={(v) => onChange(v ?? "")}
        beforeMount={(monaco) => {
          register(monaco);
          if (current.index) setTokenizer(monaco, current.index);
        }}
        onMount={handleMount}
        loading={<div className="w-full space-y-2 p-3"><div className="h-3 w-2/3 animate-pulse rounded bg-panel-3" /><div className="h-3 w-1/3 animate-pulse rounded bg-panel-3" /></div>}
        options={{
          ariaLabel,
          minimap: { enabled: false },
          fontSize: 14,
          lineHeight: 22,
          fontFamily: monoFontFamily(),
          fontLigatures: false,
          lineNumbers: "on",
          lineNumbersMinChars: 3,
          wordWrap: "on",
          scrollBeyondLastLine: false,
          renderLineHighlight: "line",
          automaticLayout: true,
          tabSize: 2,
          padding: { top: 12, bottom: 12 },
          quickSuggestions: { other: true, comments: false, strings: false },
          suggestOnTriggerCharacters: true,
          matchBrackets: "always",
          bracketPairColorization: { enabled: true },
          fixedOverflowWidgets: true,
          overviewRulerLanes: 0,
          scrollbar: { verticalScrollbarSize: 8, horizontalScrollbarSize: 8 },
        }}
      />
    </div>
  );
});
