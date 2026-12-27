# ChainReaction backend

Run from the repository root with Python 3.13 and SQLite 3.37 or newer.

```sh
uv venv --python 3.13
uv pip install -r backend/requirements-dev.txt
.venv/bin/python -m pytest -q
.venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Reuse the existing virtual environment if present. Local defaults work without a configuration file. Open http://127.0.0.1:8000/docs and use the same hostname throughout. The API checks the Host header against APP_ORIGIN.

## Configuration

Copy .env.example to .env for local overrides. Use simple KEY=value lines. Process environment variables take precedence. Restart after changing settings. Keep .env, database files, and all email outboxes private.

- APP_ORIGIN is the exact public API origin with no trailing slash. For a separate local React server set FRONTEND_ORIGIN to its exact origin, e.g. http://127.0.0.1:5173. Use the same hostname and scheme for both servers. Use fetch with credentials set to include.
- DATABASE_PATH defaults to chainreaction.db. Startup migrates schema v1 to v2. Existing accounts start unverified. Make a SQLite backup before upgrading a deployed instance.
- SESSION_HOURS defaults to 168. The session cookie is HttpOnly, SameSite=Lax and Secure for HTTPS.
- MAX_BODY_BYTES defaults to 262144. Send application/json for requests with bodies.
- REQUESTS_PER_MINUTE defaults to 240 per IP. AUTH_PER_MINUTE defaults to 10 auth POSTs per IP and 10 login attempts per email. Windows live in one process and reset on restart. Respect Retry-After on 429.
- LOG_LEVEL defaults to INFO. Request logs use route templates and request IDs. Never put credentials or codes in URLs.

## Account flows

All routes below use /api/v1/auth. Passwords must have 15 to 128 characters. Codes go in JSON bodies.

| Method and route | Body or behavior |
| --- | --- |
| POST /register | email, password. Starts a session and requests a verification code. |
| POST /login | email, password. Starts a fresh session. |
| GET /me | Returns account, workspace ID and email_verified. |
| POST /verify-email | token. Sign in to the matching account first. |
| POST /resend-verification | Signed-in session required. |
| POST /forgot-password | email. Returns the same 202 response for known and unknown accounts. |
| POST /reset-password | token, new_password. Signs out all sessions. |
| POST /change-password | current_password, new_password. Signs out all sessions. |
| POST /logout | Revokes the current session. |
| POST /logout-all | Revokes every session for the signed-in account. |

With no SMTP_HOST in development, open the newest .local-mail/chainreaction-*.eml file for the code. Files older than a day are removed on subsequent deliveries. Verification codes last 60 minutes and reset codes last 15 minutes. Only the latest code of each kind works. Wait 60 seconds before requesting a replacement. Delivery runs after the HTTP response. On mail_failure, check SMTP configuration and request a new code.

## Production

Set APP_ENV=production, APP_ORIGIN=https://your-host, an absolute DATABASE_PATH in a writable private directory, SMTP_HOST and MAIL_FROM. Set SMTP_USER and SMTP_PASSWORD together if required. Use a STARTTLS server (default port 587). Store settings in a protected server-side environment file. Production disables API docs and requires verified email for business access. Existing accounts can sign in and use resend-verification.

Run one Uvicorn worker bound to loopback behind HTTPS Nginx. Preserve the public Host, overwrite forwarded client IP and scheme headers, and trust only the loopback proxy in Uvicorn. Match the proxy body limit to MAX_BODY_BYTES. For production cookie-authenticated writes send the exact Origin header. No real email service is bundled. Verify sending with a controlled inbox before opening registration.

## Errors

Errors return an error object with code, message, details and request_id. The same ID is in X-Request-ID. Validation details contain field and reason. Use the ID to correlate failures with server logs.

## Background recovery and live updates

Run exactly one Uvicorn worker per SQLite database. The worker runs one asynchronous job at a time, in submission order. Defaults allow three waiting jobs, one outstanding job per workspace, 180 seconds per running handler, 250 progress events per run, and 15 seconds between idle heartbeats. Adjust JOB_QUEUE_SIZE, JOB_TIMEOUT_SECONDS, JOB_EVENT_LIMIT and SSE_HEARTBEAT_SECONDS before startup.

All endpoints below use /api/v1 and the same authenticated session as business CRUD.

| Method and path | Behavior |
| --- | --- |
| POST /simulations/{simulation_id}/recovery-runs | Returns 202 with run_id, status and events_url. Live mode requires a configured runner (503 if missing) and saved baseline and disruption results (409 if missing). |
| GET /recovery-runs/{run_id} | Poll for status, last_sequence, iteration_count and failure details. |
| GET /recovery-runs/{run_id}/events | Receive server-sent events in sequence order. |
| POST /recovery-runs/{run_id}/cancel | Cancel an active or queued run. A terminal run returns 409. |

In development, append `?mode=check` to the POST URL to decode a real saved snapshot and report entity counts. This does not run AI, compute results or change simulation status. Check mode is disabled in production. Without a live handler, live submissions return 503. Duplicate active submissions for a scenario return 409. Queue saturation and workspace limits return 429.

### Frontend connection

Use the returned events_url immediately after submission. Every event has a named event type. Parse event.data as JSON for run_id, sequence_number, timestamp, event_type, message, agent_name and payload. Each stream has its own integer IDs starting at 1. Close EventSource on run_completed, run_failed or run_cancelled. The browser can resume using Last-Event-ID. For a new connection after reload, append `?after=12` to start after sequence 12. The header takes precedence. A fully consumed terminal stream returns 204. Poll the status endpoint if streaming fails.

```js
const source = new EventSource(run.events_url, { withCredentials: true })
for (const type of [
  "run_queued", "run_started", "snapshot_checked", "agent_started", "agent_completed",
  "tool_started", "tool_completed", "iteration_started", "iteration_completed",
  "strategy_proposed", "validation_failed", "simulation_completed", "strategy_ranked",
  "run_completed", "run_failed", "run_cancelled"
]) {
  source.addEventListener(type, event => {
    renderUpdate(JSON.parse(event.data))
    if (["run_completed", "run_failed", "run_cancelled"].includes(type)) source.close()
  })
}
```

The backend permits up to three streams per workspace and 32 total. Disconnecting does not cancel a job. Replay uses the SQLite event log in batches of 32. History is removed with its parent simulation. Nginx should disable buffering and caching for the event route and use a read timeout longer than the heartbeat interval.

### Teammate integration

Register the orchestrator with `create_app(settings, runner=adapter)` in backend/main.py. The default app has no live runner. The signature is `async def adapter(context: RecoveryContext, emit) -> RecoveryResult`. Import RecoveryContext from schemas.recovery and RecoveryResult from schemas.strategy. See tests/test_strategies.py for a working test adapter.

- Read `context.run_id`, `context.simulation`, `context.baseline` and `context.disrupted`. Live runs receive both saved results. Use the frozen `context.simulation.business_snapshot` and `context.simulation.disruption` for all evaluations.
- Return a RecoveryResult with matching run_id and simulation_id, iteration_count (up to three, at least the number of iteration_started events), and candidates across all iterations. Give each strategy a fresh UUID across runs. Each candidate carries its typed strategy and simulator result. The backend independently simulates each strategy and computes final feasibility, ranking, outcome and best_strategy_id.
- Raise provider or integration errors. Returning None fails the job. For a genuine search with no candidates, return outcome `infeasible` with an explanation in unmet_objectives.
- The backend writes candidates, daily results, run summary and terminal event in a single SQLite transaction. A cancelled or failed run publishes no candidates. The adapter should never write database rows or lifecycle events.

Call `await emit(event_type="tool_completed", agent_name="procurement", message="Checked supplier capacity", payload={"count": 2})` for public progress. See schemas/recovery.py for accepted event names. Never include secrets, private reasoning or raw provider responses. The service owns lifecycle events, IDs and timestamps. Each progress payload is limited to 8 KiB of serialized JSON. The fourth iteration_started event fails the run.

Keep work cancellable. Await network calls with provider timeouts, propagate cancellation, and avoid blocking the event loop. Job deadlines are cooperative. A server shutdown or restart marks unfinished work failed with INTERRUPTED instead of repeating external calls. The queue, timeout and SSE tests use local handlers without calling Groq.

## Deterministic simulations

Keep V1 Engine Mock off. Open a saved scenario, select Run Baseline, then Run Disruption and open Results & Comparison. These operations use the authenticated workspace and the scenario's frozen snapshot. No Groq key or recovery worker is required for the calculations.

All paths below follow /api/v1/simulations/{simulation_id}. Both POST requests use empty bodies.

| Route | Behavior |
| --- | --- |
| POST /baseline | Evaluate normal operations and persist the SimulationResult. |
| POST /disruption | Require a baseline and saved disruption, then evaluate without recovery. |
| GET /results | Return baseline and disrupted, each null until evaluated. |
| GET /comparison | Return both results and the frozen version. Includes the latest completed live recovery or null. Supply `?run_id=UUID` for a specific run belonging to the scenario. |

A successful baseline locks the draft. To change the business inputs or disruption, save a new scenario. Reruns replace only the corresponding result. Snapshots support multiple suppliers, materials, products, factories, warehouses, customer orders and connections. Each factory makes its configured product. Each product needs a factory and a bill of materials. A 422 includes structured engine issues and leaves prior results unchanged. A 409 indicates a missing prerequisite, concurrent edit or active run. A 429 indicates the single execution slot is occupied. Retry after the indicated delay.

Run the API integration tests from the repository root with `.venv/bin/python -m pytest -q tests/test_execution.py`.

### Production and fulfillment

For a single product without explicit warehouse-to-order routing, the original make-to-stock behavior is preserved. For multiple products or explicit warehouse-to-order routing, the engine uses existing finished goods first and produces against outstanding orders and today's demand. Scarce inputs go to lower priority numbers first, then older demand, then order UUID. Factories making the same product run in ascending unit operating cost, then factory UUID. A production cap or breakdown affects only its target factory. These are deterministic scheduling rules, not an optimization guarantee.

Daily production and finished inventory use product IDs, raw inventory and arrivals use material IDs, and fulfillment and backlog use order IDs. Each sale uses the price of the delivered product. The existing UI totals units across products.

### Warehouse routing and combined disruptions

Each warehouse has its own combined raw and finished storage limit. Daily `warehouse_inventory` maps each warehouse ID to its `raw_inventory` and `finished_inventory`. The top-level daily maps still total all sites. Old saved results default to an empty location map.

Supplier → warehouse and warehouse → factory material links restrict receipts and inputs. Factory → warehouse and warehouse → order (or customer) product links restrict outputs and delivery. Without a matching link for that endpoint and cargo, all warehouses are eligible. Stock can be drawn from multiple sites on the same day. Shipments with fewer destinations go first, then supplier UUID. Receipts split across eligible sites in UUID order. This greedy policy can report insufficient space even if a different assignment would fit. Production consumes local inputs first to free output space. Transfers between warehouses and per-edge transport overrides are outside this model.

To combine events through the API, include `additional` on the usual disruption object. It accepts an array of ordinary disruption objects. All dates and targets must be valid for the frozen snapshot. Overlapping effects on the same target and type use the highest severity or multiplier each day. The dashboard currently edits and labels only the primary event.

```json
{
  "name": "Supply and production outage",
  "disruption": {
    "type": "supplier_shutdown", "target_id": "00000000-0000-4000-8000-000000000003",
    "start_day": 1, "duration_days": 3,
    "additional": [
      {"type": "factory_breakdown", "target_id": "00000000-0000-4000-8000-000000000007",
       "start_day": 2, "duration_days": 2, "severity": 0.5}
    ]
  }
}
```

### Recovery and approval endpoints

All paths below use the authenticated `/api/v1` prefix. Startup automatically upgrades SQLite to version 3.

| Request | Response |
| --- | --- |
| GET /recovery-runs/{run_id}/strategies | Candidate array in rank order followed by infeasible entries. Empty before publication and for check runs. |
| GET /strategies/{strategy_id} | Candidate including the engine result and validation issues. Unknown or inaccessible IDs return 404. |
| POST /simulations/{simulation_id}/apply-strategy | Send `{"strategy_id":"<uuid>","confirmed":true}` and receive the updated Simulation. |

Approval records a simulated selection only. It leaves the business, snapshot, baseline and disrupted results unchanged. Repeating the same approval returns the existing selection. A different feasible candidate from a completed live run on this scenario may be explicitly selected. Invalid confirmation or an ineligible strategy returns 422. An active run blocks selection changes with 409. Comparison reports the chosen strategy separately from the highest-ranked improving candidate. The latter is null for infeasible or non-improving searches.

Run `python -m pytest -q tests/test_strategies.py` to exercise persistence, ranking, approval and failure handling locally with temporary databases and no provider calls.

## Synthetic furniture demo

Click **Create furniture demo** on the dashboard or New Business screen. Each click creates a separate editable business and opens a frozen draft for a seven-day primary supplier shutdown. If mock mode is on, the button indicates that successful creation switches it off. Run Baseline should fulfill 700 chairs. Run Disruption should fulfill 200, leaving 500 in backlog. No agent or Groq key is required for these two runs.

Authenticated `POST /api/v1/businesses/demo/furniture` takes no body and returns the draft Simulation (201). The server copies the furniture_v1 dataset with fresh IDs, descriptive names, a 1,000-unit warehouse limit and five persisted connections. All inserts share one SQLite transaction. To simulate edits, create a new scenario from the updated business.
