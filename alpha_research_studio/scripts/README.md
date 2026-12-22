# Studio scripts

Studio entry points go here, e.g. starting the dev server or running parity checks. There are none yet.

Conventions, following the repository's own rules:

- Each script bootstraps `sys.path` itself. It never relies on the current working directory.
- No hard-coded absolute paths. Locations come from env vars (`.env.example`) or `shared.paths`.
- Scripts write only to `STUDIO_STORAGE_DIR` or other folders inside `alpha_research_studio/`.
- The repository's `scripts/` folder is not modified. If one of its scripts is useful, it is run as-is with output redirected into the studio. It is never edited.
