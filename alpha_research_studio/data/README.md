# Studio data

This folder is studio-local and writable: simulation jobs, cached results and small samples or fixtures.
Everything here except this README is gitignored.

The research dataset (`research_data/`, ~68 GB) is **not** copied here. The backend reads it in place,
read-only, through `shared.data.matrix.MatrixStore` (with `QUANT_DATA_DIR` set as needed). Published
research outputs in `artifacts/` are never written to from the studio.
