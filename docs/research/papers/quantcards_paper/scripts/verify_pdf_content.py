from pathlib import Path
PAPER_DIR = Path(__file__).resolve().parents[1]  # papers/<version>/
REPO_ROOT = Path(__file__).resolve().parents[3]
import os
import pypdf # if available, or try importing standard tools

try:
    import pypdf
    reader = pypdf.PdfReader(PAPER_DIR / "paper.pdf")
    num_pages = len(reader.pages)
    print(f"Total pages in paper.pdf: {num_pages}")
    
    question_marks = []
    for idx, page in enumerate(reader.pages, 1):
        txt = page.extract_text() or ""
        # Check for ?? (broken references)
        if "??" in txt:
            question_marks.append((idx, "?? found"))
        print(f"Page {idx}: length {len(txt)} chars | First 60 chars: {txt[:60].strip()!r}")
        
    if question_marks:
        print("WARNING: Unresolved references found:", question_marks)
    else:
        print("VERIFIED: Zero '??' unresolved references across all pages!")

except Exception as e:
    print(f"pypdf check error: {e}")
    # Fallback to checking pdf metadata with basic python or pdftotext if available
