import data from "./examples.json";

export interface ExampleAlpha {
  name: string;
  /** One-line economic idea. */
  idea: string;
  expression: string;
}

/** Curated starter alphas (validated by the backend test `test_frontend_examples.py`). */
export const EXAMPLES: ExampleAlpha[] = data;

export const editorHref = (expression: string) => `/editor?expr=${encodeURIComponent(expression)}`;
