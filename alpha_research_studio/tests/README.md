# Studio tests

The tests live next to the code they test:

- Backend: `backend/tests/` (pytest, run from the backend venv: `python -m pytest`).
- Frontend: `frontend/src/**/*.test.ts(x)` (vitest: `npm test`).

The root `python -m pytest` does not collect either. Results are in `docs/TESTING_REPORT.md`.
