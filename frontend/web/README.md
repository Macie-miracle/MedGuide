# MediGuide web (Next.js)

Public pages and admin screens for MediGuide. See the repository README for the full setup.

```bash
cp .env.example .env.local   # MEDIGUIDE_API_URL points at the FastAPI backend
npm install
npm run dev                  # http://localhost:3000
npm test && npm run lint && npm run typecheck && npm run build
```

The browser never holds API tokens: `/api/session` signs in and stores them in httpOnly
cookies, and `/api/mg/*` forwards requests to the backend with the token attached
(`src/lib/server/bff.ts`). Writes need the `x-mediguide: 1` header and a same-site Origin.
