# Frontend deployment (Vercel)

Nothing has been deployed. These are the manual steps for the owner.

## 1. Google OAuth client (Google Cloud Console)

1. **Project:** create or select a Google Cloud project.
2. **OAuth consent screen:**
   - User type **External**.
   - App name, support e-mail, and the authorised domain of the Vercel deployment.
   - Scopes: `openid`, `email`, `profile` only.
   - Publish the app when ready. While in "Testing", only listed test users can sign in.
3. **Credentials:** create an *OAuth client ID* of type **Web application**.
   - Authorised JavaScript origin: `https://<your-domain>`.
   - Authorised redirect URI: `https://<your-domain>/api/auth/callback/google`.
   - For preview deployments, add each preview URL's callback, or use one fixed staging domain.
4. **Values:** keep the client ID and client secret for step 3.

The sign-in requires a **verified** Google e-mail (`email_verified`). The studio account is
created on the first sign-in, through the backend `POST /auth/sync`. If that call fails, the
sign-in fails with a message instead of creating a half-signed-in session.

## 2. Vercel project

- **Import** the Git repository.
- **Root Directory:** `alpha_research_studio/frontend`.
- **Framework:** Next.js, detected automatically. The build command is the default `next build`;
  the `prebuild` script copies Monaco's files into `public/monaco` (served locally, no CDN).
- **Node.js:** 20.9 or newer (22 recommended).

## 3. Environment variables (Vercel → Settings → Environment Variables)

| Variable | Value | Notes |
| --- | --- | --- |
| `AUTH_SECRET` | random ≥ 32 bytes (`npx auth secret` or `openssl rand -base64 33`) | encrypts the session cookie |
| `AUTH_GOOGLE_ID` | OAuth client ID | |
| `AUTH_GOOGLE_SECRET` | OAuth client secret | |
| `AUTH_URL` | `https://<your-domain>` | optional on Vercel; set it for a custom domain |
| `STUDIO_BACKEND_URL` | `https://studio-api.example.com` | server-side only; never exposed to the browser |
| `STUDIO_API_KEY` | same value as the backend | server-side only |
| `STUDIO_IDENTITY_JWT_SECRET` | same value as the backend | server-side only |
| `STUDIO_MAINTENANCE_GATE` | `user:password` (optional) | HTTP basic-auth gate over the whole site for a soft launch |
| `NEXT_TELEMETRY_DISABLED` | `1` (optional) | disables Next.js anonymous telemetry during builds |

- **No `NEXT_PUBLIC_*` variables:** the browser never learns the backend address.
- **No dev sign-in:** do **not** set `STUDIO_DEV_LOGIN` on Vercel. It is ignored there
  (`VERCEL` is set), and the production backend rejects `dev` identities anyway.

## 4. Deploy and check

1. Deploy, then open `/`. The status dot in the header should read "Simulations available".
   It reads "unreachable" if the backend URL or key is wrong.
2. Open `/docs` and `/datasets`. They are rendered on the server from the backend.
3. Sign in with Google, open the Alpha Editor, run the example on U20, and wait for the result.
4. Account → check quota usage. Optionally test deleting a throwaway account.

## 5. Edge rate limiting

Create the Vercel Firewall rule(s) in [EDGE_RATE_LIMITING.md](EDGE_RATE_LIMITING.md) before
announcing the site.

## Security behaviour

- **Proxy (`/api/studio/*`):**
  - Requires a same-origin `Origin` header on POST, PATCH and DELETE (CSRF).
  - Limits request bodies to 64 KB and gives upstream calls a 30 s timeout.
  - Drops browser cookies, auth headers and `X-Studio-*` headers before forwarding.
  - Mints a 60-second identity token per request for signed-in users.
- **Private pages** (`/library`, `/simulations`, `/compare`, `/account`) redirect anonymous
  visitors to `/signin` (`src/proxy.ts`).
- **Public pages:** the editor, documentation and dataset pages work without an account. Running
  and saving need a sign-in.
