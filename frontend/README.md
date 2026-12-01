# NovaMind AI frontend — Phase 09A

React + TypeScript + Vite. This stage is a local UI preview and live API client, not a deployed frontend.

From repo root: `python scripts/export_frontend_demo.py`. In frontend: `npm install`, `npm run build`, `npm run dev`. Open http://localhost:5173 (not 127.0.0.1 for Cognito callback). Demo mode is the default; all its data is synthetic and reads only from the generated file. No fake AI responses. `public/demo-data.json` is ignored; generate it again for a local preview. Do not include it in a live deployment; a live build must remove it first.

For live mode, configure `.env.local` from `.env.example` with `VITE_MODE=live` and the API origin, Cognito HTTPS domain, and public client ID. These are public configuration, never secrets. Live hosting, callback/logout URLs, CORS and cloud verification are Phase 09B/10. Access token stays in JavaScript memory; refresh token and ID token are discarded. Reload requires sign-in. PKCE S256 and OAuth state are used; API Gateway verifies access tokens and backend checks current membership. UI roles are not authorization. Command polling is bounded; use Check status on timeout. A failed submission can be retried with the same in-memory idempotency key and unchanged payload. Reloading the page loses this transient state; do not resubmit ambiguous transactions after reload without checking the command first.

Live inventory API currently provides SKU and quantity only; product name/category and reorder thresholds are demo-only until a catalog API is introduced. Live reorder insight is via MCP-backed questions. Preference controls require the existing optional Memory flag. No browser AWS credentials, no real customer data.
