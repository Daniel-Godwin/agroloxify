# Agroloxify Web

Owner-facing Next.js dashboard for **Kyshlox System 02**.

## What's in this drop

- Login page at `/login`
- Root page at `/` that redirects to `/login` or `/dashboard` based on auth state
- Dashboard at `/dashboard` that:
  - Loads the current user from `GET /api/v1/users/me`
  - Loads the farm from `GET /api/v1/farms/me` if the user has one
  - Shows a **Create farm** card if the user has no farm yet
  - After farm creation, calls `/auth/reissue` so the JWT gets the farm binding
  - Logout button that clears the cookie
- Next.js API routes that proxy to the FastAPI backend:
  - `POST /api/auth/login` — logs in, sets httpOnly cookie
  - `POST /api/auth/logout` — clears cookie
  - `POST /api/auth/reissue` — calls backend reissue, rotates cookie
  - `POST /api/farms` — creates farm on the backend

## Not in this drop (deferred)

Registration UI — for now, register through Swagger UI at
`http://127.0.0.1:8000/docs`, then log in through the web UI.
Plot creation, media upload, satellite views — future sessions.

## Auth model

Access token is stored in an **httpOnly cookie** set by the Next.js API
routes. The browser never touches the token directly — protects against
XSS token theft. All backend calls are proxied through Next.js API
routes so the cookie is added server-side.

## First run

```powershell
cp .env.local.example .env.local
# Edit .env.local if your backend is not at http://127.0.0.1:8000

npm install --legacy-peer-deps
npm run dev
```

Open `http://localhost:3000`. You should be redirected to `/login`.

Register a user first via Swagger UI:
- Open `http://127.0.0.1:8000/docs`
- POST `/api/v1/auth/register` with `email`, `full_name`, `password`
- Write down the email + password

Then log in through the web UI at `http://localhost:3000/login`.

## Repo layout note

This lives inside the monorepo at `agroloxify/web/`. The backend is at
`agroloxify/app/`. Both share the same git history but deploy independently
(Render for backend, Vercel for frontend).
