from pathlib import Path
PAPER_DIR = Path(__file__).resolve().parents[1]  # papers/<version>/
REPO_ROOT = Path(__file__).resolve().parents[3]
import re

with open(PAPER_DIR / "paper.tex", "r", encoding="utf-8") as f:
    lines = f.readlines()

print(f"Total lines: {len(lines)}")

# 1. Check for single backticks (not ``)
single_backticks = []
for idx, line in enumerate(lines, 1):
    # replace `` with XX
    clean = line.replace("``", "  ").replace("''", "  ")
    if "`" in clean:
        single_backticks.append((idx, line.strip()))

print(f"Single backtick lines found: {len(single_backticks)}")
for idx, l in single_backticks:
    print(f"  Line {idx}: {l}")

# 2. Check for unescaped underscores outside math mode
unescaped_underscores = []
for idx, line in enumerate(lines, 1):
    # ignore comments
    if line.strip().startswith("%"):
        continue
    # remove inline math $...$ and displayed math \[...\]
    # quick strip of math mode
    stripped = re.sub(r'\$[^$]*\$', '', line)
    # remove \_
    stripped = stripped.replace(r'\_', '')
    # remove \url{...}
    stripped = re.sub(r'\\url\{[^}]*\}', '', stripped)
    # remove \href{...}{...}
    stripped = re.sub(r'\\href\{[^}]*\}\{[^}]*\}', '', stripped)
    # remove \label{...}, \ref{...}, \cite{...}, \includegraphics{...}, \input{...}
    stripped = re.sub(r'\\(label|ref|cite|includegraphics|input)\{[^}]*\}', '', stripped)
    if "_" in stripped:
        unescaped_underscores.append((idx, line.strip(), stripped.strip()))

print(f"\nUnescaped underscore lines found: {len(unescaped_underscores)}")
for idx, l, s in unescaped_underscores:
    print(f"  Line {idx}: {l}")
