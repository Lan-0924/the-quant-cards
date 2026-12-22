# Studio frontend

Next.js 16 (App Router), TypeScript, Tailwind 4, Auth.js v5 (Google), TanStack Query, Monaco
(served locally from `public/monaco`), Plotly (basic bundle).

- **Vercel Root Directory:** `alpha_research_studio/frontend`. Environment variables are listed in
  `.env.example` and `../docs/operations/DEPLOYMENT_FRONTEND.md`.
- **Backend access:** the browser calls only `/api/studio/*`, a server-side proxy that adds the
  API key and a short-lived identity token. No backend URL or secret reaches the browser.
- **Scripts:** `npm run dev | build | start | lint | typecheck | test`.
