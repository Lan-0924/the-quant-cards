// Copies the prebuilt Monaco editor (node_modules/monaco-editor/min/vs) into public/monaco/vs
// so the editor is served from this site's own origin. No CDN is used at runtime.
// Runs automatically before `next dev` and `next build` (predev / prebuild).
import { cpSync, existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const pkgPath = join(root, "node_modules", "monaco-editor", "package.json");
const version = JSON.parse(readFileSync(pkgPath, "utf8")).version;
const source = join(dirname(pkgPath), "min", "vs");
const target = join(root, "public", "monaco", "vs");
const marker = join(root, "public", "monaco", "VERSION");

if (existsSync(marker) && readFileSync(marker, "utf8").trim() === version && existsSync(join(target, "loader.js"))) {
  console.log(`monaco-editor ${version} already in public/monaco`);
} else {
  rmSync(join(root, "public", "monaco"), { recursive: true, force: true });
  cpSync(source, target, { recursive: true });
  writeFileSync(marker, `${version}\n`);
  console.log(`copied monaco-editor ${version} to public/monaco/vs`);
}
