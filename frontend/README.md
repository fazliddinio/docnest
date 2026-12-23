# DocNest web app

Next.js 15 (App Router), TypeScript, Tailwind CSS, TanStack Query and Zustand. Setup is described in
the [main README](../README.md).

The browser never sees the API tokens. `app/api/auth/*` stores them in httpOnly cookies, and
`app/api/proxy/*` forwards requests to the backend, refreshes an expired token once, and checks a CSRF
token on requests that change data.

```bash
npm ci
npm run dev          # http://localhost:3000, expects the API on port 8000
npm run lint && npm run type-check && npm test
npm run build
```

`NEXT_PUBLIC_API_URL` in `.env.local` sets the backend address.
