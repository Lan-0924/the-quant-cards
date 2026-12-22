import { Fragment } from "react";

/**
 * Renders docstring text from the QuantCard engine: paragraphs separated by blank lines,
 * ``inline code`` spans and indented literal blocks. Plain text only (no HTML injection).
 */
export function DocText({ text }: { text: string }) {
  const blocks = text.split(/\n\s*\n/);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n");
        const literal = lines.every((l) => /^\s{2,}\S/.test(l) || !l.trim());
        if (literal || block.trimEnd().endsWith("::")) {
          return (
            <pre key={i} className="num">
              <code>{block.replace(/::\s*$/, ":")}</code>
            </pre>
          );
        }
        return <p key={i}>{inline(lines.map((l) => l.trim()).join(" "))}</p>;
      })}
    </>
  );
}

function inline(text: string) {
  const parts = text.split(/``([^`]+)``|`([^`]+)`/g);
  const out: React.ReactNode[] = [];
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i]) out.push(<Fragment key={`t${i}`}>{parts[i]}</Fragment>);
    const code = parts[i + 1] ?? parts[i + 2];
    if (code) out.push(<code key={`c${i}`}>{code}</code>);
  }
  return out;
}
