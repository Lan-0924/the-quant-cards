import subprocess
import os
import sys

from pathlib import Path

paper_dir = str(Path(__file__).resolve().parent.parent)
pdflatex_bin = "pdflatex"
bibtex_bin = "bibtex"

def run_cmd(cmd_list, desc):
    print(f"=== Running: {desc} ===")
    res = subprocess.run(cmd_list, cwd=paper_dir, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if res.returncode != 0:
        print(f"FAILED: {desc} (code {res.returncode})")
        print("STDOUT:\n", res.stdout[-2000:] if len(res.stdout) > 2000 else res.stdout)
        print("STDERR:\n", res.stderr[-2000:] if len(res.stderr) > 2000 else res.stderr)
        sys.exit(res.returncode)
    else:
        print(f"SUCCESS: {desc}")
    return res

# Pass 1: pdflatex
run_cmd([pdflatex_bin, "-halt-on-error", "-disable-installer", "-interaction=nonstopmode", "main.tex"], "pdflatex Pass 1")

# Pass 2: bibtex (if needed or verify bbl)
# If main.bbl exists, bibtex can be run or skipped; let's test running bibtex
# run_cmd([bibtex_bin, "-disable-installer", "main"], "bibtex")

# Pass 3: pdflatex
run_cmd([pdflatex_bin, "-halt-on-error", "-disable-installer", "-interaction=nonstopmode", "main.tex"], "pdflatex Pass 2")

# Pass 4: pdflatex (Final)
run_cmd([pdflatex_bin, "-halt-on-error", "-disable-installer", "-interaction=nonstopmode", "main.tex"], "pdflatex Pass 3 (Final)")

import shutil
shutil.copyfile(os.path.join(paper_dir, "main.pdf"), os.path.join(paper_dir, "paper.pdf"))
print("Copied main.pdf to paper.pdf")

print("\n=== Compilation Pipeline Completed Successfully! ===")
