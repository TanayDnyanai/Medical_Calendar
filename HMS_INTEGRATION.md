# HMS ↔ Clinic Calendar integration

One-page handoff for the Hospital Management System team.

## What the calendar service provides

- **Service URL** (after deploy): `https://<calendar-service-host>`
- **Embed script**: `https://<calendar-service-host>/embed/widget.js`
- **Health check**: `GET /health` → `{"status":"ok","data_source":"neon"}`
- A sandboxed iframe calendar with day/week/month views, doctor search,
  selected-doctor schedules, holiday/off-day messages and role-aware actions.

The calendar is **stateless**: it keeps no login sessions. Every request is
authorised by a JWT that the HMS issues.

## What the HMS must provide

1. A short-lived JWT for the currently logged-in user.
2. A popup/modal in the HMS UI with a "Calendar" button.
3. Two exact origins: the HMS origin and the calendar service origin.

## Step 1 — Calendar service configuration

Set these on the deployed calendar service (never commit real values):

```env
DATABASE_URL=postgresql://...pooler.../db?sslmode=require
DATABASE_URL_UNPOOLED=postgresql://.../db?sslmode=require
AUTH_MODE=jwt
JWT_SECRET=<same secret the HMS signs tokens with>
JWT_ALGORITHM=HS384
MEDINEXA_ORIGIN=https://<hms-origin>
CORS_ORIGINS=https://<hms-origin>
ALLOW_PATIENT_BOOKING=true
```

`MEDINEXA_ORIGIN` must be the **exact** HMS origin (scheme + host + port, no
trailing slash). The iframe posts its `auth-ready` message to this origin; if
it is wrong or blank, the popup cannot authenticate.

## Step 2 — HMS token endpoint

Add a small authenticated endpoint that returns a fresh token for the current
user. It must be signed with the same `JWT_SECRET` and algorithm as above.

Required claims:

| Claim | Required | Value |
|---|---|---|
| `role` | Yes | `ADMIN`, `DOCTOR`, `RECEPTIONIST` or `PATIENT` |
| `userId` | Yes | HMS user id (used for doctor/patient lookup) |
| `exp` | Yes | Short lifetime, e.g. 5–15 minutes |
| `sub`, `fullName` | Optional | Display/audit only |

Example response from your endpoint:

```json
{ "token": "<signed JWT>" }
```

Never expose `JWT_SECRET` to the browser. Generate the token server-side.

## Step 3 — HMS popup

```html
<button id="open-calendar">My calendar</button>

<div id="calendar-modal" hidden>
  <div id="clinic-calendar"></div>
</div>

<script src="https://<calendar-service-host>/embed/widget.js" data-auto="false"></script>
<script>
  const modal = document.getElementById("calendar-modal");
  const mount = document.getElementById("clinic-calendar");

  document.getElementById("open-calendar").addEventListener("click", async () => {
    const { token } = await fetch("/api/calendar-token").then((r) => r.json());
    window.ClinicCalendar.mount(mount, {
      token,
      view: "week",
      height: 720,
      origin: "https://<calendar-service-host>",
    });
    modal.hidden = false;
  });

  // In embed mode the calendar shows its own ✕. Clicking it removes the
  // iframe and fires this event, so the host only has to hide its modal.
  mount.addEventListener("clinic-calendar:close", () => {
    modal.hidden = true;
  });
</script>
```

`data-auto="false"` stops the widget mounting before a token exists. The token
is sent to the iframe with a targeted `postMessage` — it never appears in the
URL, browser history or server logs.

The calendar renders its own **✕** in the top-right when embedded. It removes
the iframe and fires `clinic-calendar:close`; the host just hides its overlay.
A host that prefers its own close button can still call
`window.ClinicCalendar.close()`, but must also hide its modal (the calendar
cannot touch the host page).

## Step 4 — User mapping in Neon

| HMS role | Mapping requirement |
|---|---|
| `DOCTOR` | `doctor_profiles.medinexa_user_id` = token `userId` |
| `PATIENT` | `patient_profiles` row keyed by token `userId` |
| `RECEPTIONIST`, `ADMIN` | No mapping needed; any valid token works |

Without the mapping, a doctor/patient token is rejected with HTTP 403.

## Optional controls

```js
window.ClinicCalendar.navigate("2026-12-03", "day");
window.ClinicCalendar.refresh();
window.ClinicCalendar.setToken(newJwt);
window.ClinicCalendar.close();
```

Events bubble on the mount element: `clinic-calendar:appointmentBooked`,
`clinic-calendar:appointmentChanged`, `clinic-calendar:error` and
`clinic-calendar:close` (in-popup ✕ clicked).

## Quick test checklist

- [ ] `GET /health` returns ok on the deployed service
- [ ] Clicking "My calendar" opens the modal and shows the calendar (no auth error)
- [ ] A patient sees only their own appointments
- [ ] A doctor sees only their own schedule column
- [ ] Receptionist/admin can manage appointments; only admin can edit holidays
- [ ] "Close" removes the iframe; reopening works with a fresh token
- [ ] Browser console has no `blocked by CORS` or origin errors

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| "Open this calendar from HMS to authenticate" | No token sent; check `MEDINEXA_ORIGIN` and that `openCalendar()` fetched a token |
| 401 on all API calls | `JWT_SECRET` mismatch, expired token, or wrong algorithm |
| 403 "not mapped" doctor/patient | Missing `medinexa_user_id` / `patient_profiles` row |
| CORS error in console | Add the HMS origin to `CORS_ORIGINS` |
| Blank calendar after login | Check the HMS origin against `MEDINEXA_ORIGIN` exactly (no trailing slash) |
