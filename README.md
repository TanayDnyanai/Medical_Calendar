---
title: DnyanAI Clinic Calendar
emoji: "📅"
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
---

# DnyanAI Clinic Calendar — standalone service

A self-contained, JWT-authenticated clinic calendar service designed to be
embedded into another application (e.g., the DnyanAI Hospital Management
System) as an iframe popup.

## Features

- **Day / week / month views** of doctor schedules and appointments
- **Doctor search** by name/specialization
- **Selected-doctor schedule** with available slots
- **Off-day / holiday messages** with working-day awareness
- **Role-based access**: patient, receptionist, doctor, admin
- **JWT authentication** (HS384) — the calendar verifies every request
- **Volatile / stateless** — no server-side sessions; the JWT is the only
  source of identity
- **Embeddable widget** — one `<script>` tag mounts an iframe calendar
- **Neon / Lakebase Postgres** backend

## Repo structure

```
calendar-service/
├── backend/           # FastAPI application
│   ├── app.py         # FastAPI app, CORS, static files
│   ├── config.py      # Environment configuration
│   ├── auth.py        # JWT verification + actor mapping
│   ├── deps.py        # Request-scoped actor resolution
│   ├── identity.py    # Actor dataclass
│   ├── schema.py      # Postgres schema (idempotent)
│   ├── domain.py      # Domain models (Doctor, Appointment, etc.)
│   ├── seed_holidays.py
│   ├── datasource/
│   │   ├── base.py
│   │   ├── factory.py
│   │   └── postgres.py   # Neon adapter
│   ├── routers/
│   │   ├── meta.py        # /api/meta, /api/me
│   │   ├── calendar.py    # /api/calendar, /api/day-grid, /api/stats
│   │   ├── appointments.py
│   │   ├── patients.py
│   │   ├── holidays.py
│   │   └── admin.py
│   └── services/
│       ├── calendar_service.py
│       └── booking_service.py
├── frontend/          # HTML/CSS/JS calendar UI
│   ├── index.html
│   ├── css/app.css
│   ├── js/app.js
│   ├── js/api.js
│   ├── js/util.js
│   ├── js/views/
│   │   ├── day.js
│   │   ├── week.js
│   │   └── month.js
│   └── embed/widget.js   # iframe embed loader
├── tests/             # DB-free auth + API tests
├── requirements.txt
├── requirements-dev.txt
├── pytest.ini
├── run.py
├── .env.example
├── Dockerfile
└── README.md
```

## Local development

1. Copy `.env.example` to `.env` and fill in your Neon `DATABASE_URL` and
   `JWT_SECRET`.

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Run the server:

   ```bash
   python run.py          # or: uvicorn backend.app:app --reload --port 8100
   ```

4. Open `http://localhost:8100/` in your browser.

   In demo mode (`AUTH_MODE=demo`) you can switch roles via the `X-Role`
   header. In JWT mode (`AUTH_MODE=jwt`) every request needs a valid
   `Authorization: Bearer <token>` header.

## Tests

The suite is database-free: it uses an in-memory data source that implements
the same contract as the Neon adapter, so it runs anywhere.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

It covers JWT verification (algorithm, expiry, wrong secret), MediNexa role
mapping, browser-header spoofing, patient self-scoping, and admin-only
holiday management.

## Embedding into the HMS app

Add this to any page in your host application:

```html
<div id="clinic-calendar"></div>
<script
  src="https://your-calendar-service.example.com/embed/widget.js"
  data-role="patient"
  data-view="week"
  data-token="JWT_TOKEN_FROM_YOUR_AUTH"
  data-height="720"
></script>
```

The token is sent to the iframe with a targeted `postMessage` after the
calendar announces `auth-ready`. It is never placed in the iframe URL, so it
does not leak into browser history, server logs or `Referer` headers.

The verified token must contain:

| Claim | Required | Notes |
|---|---|---|
| `role` | Yes | `ADMIN`, `DOCTOR`, `RECEPTIONIST` or `PATIENT` |
| `userId` | Yes | HMS user id; mapped to a calendar doctor/patient row |
| `exp` | Yes | Expiry |
| `sub` / `fullName` | No | Used for display |

Tokens must be signed with **HS384** using the same `JWT_SECRET` as the HMS.
Patients need a `patient_profiles` row keyed by `userId`; doctors need a
`doctor_profiles.medinexa_user_id` matching `userId`.

The widget renders an iframe. The host app communicates with it via
`window.ClinicCalendar`:

```js
window.ClinicCalendar.navigate("2026-12-02", "day");
window.ClinicCalendar.refresh();
window.ClinicCalendar.close();  // close the popup
```

Events bubble on the mount element:

```js
document.getElementById("clinic-calendar").addEventListener(
  "clinic-calendar:appointmentBooked",
  (e) => console.log("Booked:", e.detail)
);
```

In embed mode the calendar renders its own **✕** in the top-right. Clicking it
removes the iframe and fires `clinic-calendar:close`, so the host can hide its
modal.

### Popup that opens and closes

Load the widget with `data-auto="false"`, then mount when the popup opens and
close when it closes. Pass a **fresh** token each time:

```html
<div id="clinic-calendar"></div>
<script
  src="https://your-calendar-service.example.com/embed/widget.js"
  data-auto="false"
></script>

<script>
  function openCalendar(jwt) {
    window.ClinicCalendar.mount("clinic-calendar", {
      token: jwt,          // from your HMS auth
      view: "week",
      height: 720,
      origin: "https://your-calendar-service.example.com",
    });
    document.getElementById("calendar-modal").hidden = false;
  }

  function closeCalendar() {
    window.ClinicCalendar.close();
    document.getElementById("calendar-modal").hidden = true;
  }

  // The calendar's own ✕ already removed the iframe; just hide the modal.
  document
    .getElementById("clinic-calendar")
    .addEventListener("clinic-calendar:close", () => {
      document.getElementById("calendar-modal").hidden = true;
    });
</script>
```

`MEDINEXA_ORIGIN` must be set to the exact HMS origin, because the iframe posts
its `auth-ready` message to that origin. If it is unset, the host never
receives the message and the calendar cannot authenticate.

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `DATABASE_URL` | Yes | — | Pooled Neon connection string |
| `DATABASE_URL_UNPOOLED` | No | `DATABASE_URL` | Direct Neon URL for schema setup |
| `JWT_SECRET` | Yes | — | HS384 secret; must match the HMS signer |
| `JWT_ALGORITHM` | No | `HS384` | `HS256`, `HS384` or `HS512` only |
| `JWT_ISSUER` | No | — | Expected issuer claim |
| `JWT_AUDIENCE` | No | — | Expected audience claim |
| `MEDINEXA_ORIGIN` | Embed | — | HMS origin allowed to send the auth token |
| `AUTH_MODE` | No | `jwt` | `jwt` or `demo` (local dev only) |
| `CORS_ORIGINS` | No | — | Comma-separated allowed origins |
| `APP_PORT` | No | `8100` | Server port |

## Security notes

- Browser-supplied role headers are ignored in JWT mode. Role and identity
  come only from the verified token.
- `JWT_SECRET` must never be committed to version control.
- The calendar never stores sessions server-side; it is fully volatile.

## Deploy

Build and run with Docker:

```bash
docker build -t dnyanai-calendar .
docker run -p 7860:7860 --env-file .env dnyanai-calendar
```

The Dockerfile listens on **7860** to match the Hugging Face Space config
(`app_port: 7860` in the README frontmatter). If you change one, change both.
On Hugging Face, add the environment variables as Space **secrets/variables**
rather than committing an `.env` file.

### Automatic deploy from GitHub

Pushes to `main` in `TanayDnyanai/Medical_Calendar` are mirrored to the Space
`DnyanAIhelpme/Medical_Calendar_HMS` by
`.github/workflows/deploy-hf-space.yml`. So pushing to the company repo is
enough to update the live calendar.

One-time setup: add a repository secret named `HF_TOKEN`
(Settings → Secrets and variables → Actions) holding a Hugging Face token with
**write** access to the Space. After that, merging to `main` rebuilds the Space
automatically.

