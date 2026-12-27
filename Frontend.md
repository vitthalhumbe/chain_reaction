# ChainReaction | Frontend Codex handoff

**Instructions for Codex · ChainReaction v1**

Read this file as the task brief for your role. Inspect local instructions, Git status, existing files and tests before editing. Preserve other people's work. The ownership guess in §7 of AGENTS.md is stale. Vitthal owns FastAPI, SQLite, authentication, integration adapters, shared wire schemas, SSE, jobs and deployment. Work only in the paths assigned below. Don't commit, push, deploy, use paid services or change shared interfaces without team approval.

ChainReaction is a manufacturing disruption simulator. Use synthetic data, label it synthetic, and apply strategies only inside a scenario after explicit human approval. All quantitative comparisons come from the deterministic engine. Never place real orders, call suppliers or present a forecast as fact.

**Contract status.** “Existing” describes the inspected backend working tree. “V1 target” defines the exact shared shape to build against while integration is pending. A target is not a claim that an endpoint or Python module already exists. The recovery and SSE changes were local at inspection. If your checkout lacks `schemas/recovery.py` or `backend/jobs.py`, use the definitions here in role-local test doubles. Never overwrite the backend to make a mock pass. Each guide is self-contained.

## Your assignment

Own `frontend/` and its tests. Build a responsive React + TypeScript + Tailwind interface using React Flow for the twin and Recharts for results. Preserve any existing frontend tooling. Keep API calls, DTOs and mock adapters separate from views. Leave Python, shared schemas, deployment, agents and engine to their owners. Start with an authenticated business list and editor against real CRUD, then build scenario comparison against the fixture below.

**Current checkout caveat.** At inspection, FastAPI raised UnboundLocalError generating /openapi.json for the custom EventStream response. Until Vitthal explicitly declares status_code=200 on the SSE GET decorator and verifies Swagger, use this route list and the Pydantic source. Do not block on schema generation. Check for `backend/recovery.py` before expecting the job routes on your branch.

### Local connection

From the repo root with a configured Python 3.13 environment, run the API using the following command. Install backend/requirements.txt in an isolated environment if necessary. Keep the frontend dev server on 127.0.0.1 as well.

```sh
FRONTEND_ORIGIN=http://127.0.0.1:5173 .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Use `http://127.0.0.1:8000` as the local API origin. Use the browser origin in production. Prefix paths below with `/api/v1` once. Use credentials include, even across local ports. Send Content-Type application/json only when sending JSON. The session cookie is HttpOnly. Never put passwords or tokens in URLs, localStorage, analytics or logs. Do not expose Groq credentials. For 204 do not call response.json().

### Existing auth and errors

| Relative method and path | Request → response |
| --- | --- |
| GET /health | 200 with status ok |
| POST /auth/register, POST /auth/login | email, password (15–128 characters) → 201 or 200 Account plus cookie |
| GET /auth/me | 200 Account or 401 |
| POST /auth/verify-email | token (43 characters) while signed in → 204 |
| POST /auth/resend-verification | empty, signed in → 202 |
| POST /auth/forgot-password | email → generic 202 |
| POST /auth/reset-password | token, new_password → 204 and sign in again |
| POST /auth/change-password | current_password, new_password → 204 and sign in again |
| POST /auth/logout, POST /auth/logout-all | empty → 204 |

Account contains user_id, email, workspace_id and email_verified. Never submit a workspace ID. Call /auth/me on reload. In production, unverified accounts can authenticate but workspace access is gated. Offer verification and resend. In development read local codes from .local-mail/ outside the UI. A 403 may also mean a wrong browser origin. Never silently retry writes.

```json
{"error":{"code":"VALIDATION_ERROR","message":"Invalid request","details":[{"field":"body.quantity","reason":"greater_than"}],"request_id":"example"}}
```

Show 422 details near fields. A 404 may mean inaccessible data. For 409 refetch before retrying. Respect Retry-After on 429 and transient 503. A live submission with no runner gives 503. Show a clear unavailable state. Never switch to mock data automatically.

### Existing CRUD and scenario endpoints

Use B = `/businesses/{business_id}` below. Collections support GET → 200 array and POST → 201 object. Items support GET and PATCH → 200 object and DELETE → 204. PATCH sends changed fields only. IDs, timestamps and version are server-owned. Create inputs are listed below. A question mark means optional.

| Collection | Item key | POST fields |
| --- | --- | --- |
| /businesses | id | name, horizon_days, emergency_budget_minor, currency?, objective?, constraints? |
| B/materials | id | name, unit |
| B/suppliers | id | name, material_id, capacity_per_day, unit_cost_minor, lead_time_days, is_available, is_active |
| B/products | id | name, selling_price_minor |
| B/products/{product_id}/materials | material_id | material_id, units_required |
| B/factories | id | name, product_id, capacity_per_day, operating_cost_minor |
| B/warehouses | id | name, storage_limit? |
| B/warehouses/{warehouse_id}/raw-inventory | material_id | material_id, quantity |
| B/warehouses/{warehouse_id}/finished-inventory | product_id | product_id, quantity |
| B/orders | id | name, product_id, quantity, demand_type, priority, due_day? (required for once) |
| B/connections | id | source_type, source_id, target_type, target_id, exactly one of material_id or product_id, capacity?, lead_time_days?, cost_minor? |

BOM PATCH accepts units_required only. Inventory PATCH accepts quantity only. Changing an item key requires removing and recreating the link. Clearing a warehouse limit uses null. Clear an old edge cargo ID when switching to the other type. Never send template_id on business creation. There is no live template endpoint. Use manual creation or a clearly labelled local synthetic preview.

- GET B/twin → BusinessSnapshot. Refetch after writes, including nested entity edits. Keep React Flow coordinates local. If links are inferred from dependencies, distinguish them from persisted connections.
- POST B/simulations with name and optional disruption → 201 Simulation. GET B/simulations → SimulationSummary[]. GET /simulations/{id} → Simulation. PATCH that item with name or disruption (null to clear) only for inactive drafts. DELETE inactive scenarios → 204. Choose targets from the snapshot.
- POST /simulations/{id}/recovery-runs with no body → 202 Run. Append ?mode=check in development to test events with no inference. GET /recovery-runs/{run_id} → Run. POST /recovery-runs/{run_id}/cancel → Run. Keep the returned run_id and events_url to resume after reload.
- GET /recovery-runs/{run_id}/events → text/event-stream. Named events require addEventListener. Do not rely on onmessage. Append ?after=N on a new stream to resume. Automatic reconnect uses Last-Event-ID, which takes precedence. A fully consumed terminal stream returns 204. Ignore comment heartbeats. Deduplicate by run ID and sequence. Close on terminal events and unmount. Disconnecting does not cancel the job. Poll status every few seconds on transport failure and refetch persisted results on completion.

```ts
function watch(origin: string, run: Run, accept: (e: ExecutionEvent) => void, after = 0) {
  const url = new URL(run.events_url, origin) // already contains /api/v1
  url.searchParams.set("after", String(after))
  const source = new EventSource(url, {withCredentials:true})
  const terminal = ["run_completed","run_failed","run_cancelled"]
  for (const kind of ["run_queued","run_started","snapshot_checked","iteration_started",
    "iteration_completed","agent_started","agent_completed","tool_started","tool_completed",
    "strategy_proposed","validation_failed","simulation_completed","strategy_ranked", ...terminal]) {
    source.addEventListener(kind, (raw) => {
      const event = JSON.parse((raw as MessageEvent).data) as ExecutionEvent
      if (event.run_id !== run.run_id || event.sequence_number <= after) return
      after = event.sequence_number
      accept(event)
      if (terminal.includes(kind)) source.close()
    })
  }
  return () => source.close()
}
```

## V1 target · mock these routes until backend integration

Use a typed service interface with explicit mock mode. Mock responses must validate against the DTOs below. Do not infer execution success from a completed check run. S = `/simulations/{simulation_id}`. R = `/recovery-runs/{run_id}`.

| Method and path | Request and success response |
| --- | --- |
| POST S/baseline | No body → 200 SimulationResult for the saved snapshot without disruption |
| POST S/disruption | No body → 200 SimulationResult using the saved disruption, requires baseline |
| GET S/results | 200 object with baseline and disrupted, each SimulationResult or null |
| GET R/strategies | 200 Candidate[] for this run, ordered by rank then infeasible entries |
| GET /strategies/{strategy_id} | 200 Candidate |
| GET S/comparison?run_id={run_id} | 200 Comparison. Omit run_id for latest completed live run. Null recovery before any live result |
| POST S/apply-strategy | Body with strategy_id and confirmed set to true → 200 Simulation with selected_strategy_id |

Target sequence: save scenario with disruption, run baseline, run disruption, submit live recovery, observe events, fetch comparison, require explicit human approval. To change the disruption after execution, create a new scenario. Only enable approval for a feasible candidate from a completed live run on this scenario. A 409 means missing prerequisite or conflict. A 422 means invalid selection or confirmation. Approval stores a simulated selection only. Repeating the same approval is idempotent.

### Completion checks

Demonstrate login and verification, CRUD in dependency order, refresh and session expiry, graph and scenario history, job replay without duplicates, fallback polling, cancellation, mock comparison and confirmation. Show empty, loading, validation, partial recovery, infeasible and provider failure states. Format paise as INR only for display. Label all mock data. Run frontend tests, typecheck and a production build. Report test commands, modified paths and any remaining mock bindings.

## V1 target · synthetic template handoff

The simulator teammate supplies `backend/datasets/furniture_v1.json` containing exactly the **business_snapshot** value from the fixture, without the scenario or strategy. Template IDs are stable strings. Local entity UUIDs identify relationships only within a template. Vitthal will assign fresh IDs, rewrite all references and attach the authenticated workspace atomically when cloning. Template metadata is server-owned. Do not send client-supplied workspace IDs.

| Planned endpoint under /api/v1 | Success shape |
| --- | --- |
| GET /templates | 200 array of objects with template_id, name, description and synthetic (true) |
| GET /templates/{template_id} | 200 object with those four fields and business_snapshot |
| POST /businesses with template_id and name | 201 Business. Optional horizon_days and emergency_budget_minor override template defaults |

Until template import lands, the current BusinessCreate rejects template_id. Use a local preview or the existing manual CRUD sequence. Never silently fall back to a synthetic business after a failed request.

## Existing input contract

The following TypeScript notation describes serialized JSON for every language. UUIDs are strings on the wire, Python UUIDs in Pydantic. Use snake_case. All keys shown are present on reads. Nullable fields use JSON null. Money is integer paise (₹500 = 50000). Use integers for units, days, priority and capacities. Days start at 1. Use UTC ISO 8601 timestamps. Arrays are arrays even when empty.

```ts
type ID = string
type Money = number
type Units = Record<ID, number>
type Entity = {id: ID, business_id: ID, name: string}
type Business = {
  id: ID, name: string, template_id: string|null, currency: "INR",
  horizon_days: number, emergency_budget_minor: Money,
  objective: Record<string,unknown>, constraints: Record<string,unknown>,
  version: number, created_at: string, updated_at: string
}
type Material = Entity & {unit: string}
type Supplier = Entity & {
  material_id: ID, capacity_per_day: number, unit_cost_minor: Money,
  lead_time_days: number, is_available: boolean, is_active: boolean
}
type Product = Entity & {selling_price_minor: Money}
type BOMItem = {business_id: ID, product_id: ID, material_id: ID, units_required: number}
type Factory = Entity & {product_id: ID, capacity_per_day: number, operating_cost_minor: Money}
type Warehouse = Entity & {storage_limit: number|null}
type Stock = {business_id: ID, warehouse_id: ID, quantity: number}
type Order = Entity & {
  product_id: ID, quantity: number, demand_type: "daily"|"once",
  due_day: number|null, priority: number
}
type NodeKind = "supplier"|"factory"|"warehouse"|"customer"|"order"
type Edge = {
  id: ID, business_id: ID, source_type: NodeKind, source_id: ID,
  target_type: NodeKind, target_id: ID, material_id: ID|null, product_id: ID|null,
  capacity: number|null, lead_time_days: number|null, cost_minor: Money|null
}
type BusinessSnapshot = {
  business: Business, materials: Material[], suppliers: Supplier[], products: Product[],
  product_materials: BOMItem[], factories: Factory[], warehouses: Warehouse[],
  raw_inventory: (Stock & {material_id: ID})[],
  finished_inventory: (Stock & {product_id: ID})[], orders: Order[], connections: Edge[]
}
type Disruption = {
  type: "supplier_shutdown"|"factory_breakdown"|"demand_surge",
  target_id: ID, start_day: number, duration_days: number,
  severity: number|null, multiplier: number|null
}
type SimulationSummary = {
  id: ID, business_id: ID, name: string, business_version: number,
  disruption: Disruption|null, status: string, selected_strategy_id: ID|null,
  created_at: string, updated_at: string
}
type Simulation = SimulationSummary & {business_snapshot: BusinessSnapshot}
```

The Pydantic definitions are in `schemas/business.py`, `schemas/entities.py` and `schemas/simulation.py`. Use the saved snapshot throughout a comparison. Later business edits must never change it. A simulation is a saved scenario, a run is one recovery attempt, and a strategy is one candidate in that attempt. Never interchange their IDs.

- Business horizon 1–365. Names and units trim to 1–120 characters. Numeric inputs are strict JSON integers in the safe range 0 through 9007199254740991, except positive quantities for BOM and orders. Zero capacity, stock, price and budget are valid. Storage combines raw and finished units. Null means unlimited.
- Both customer and order nodes reference an order ID. Endpoints must differ and exist in this business. An edge carries exactly one material or product. The furniture fixture needs no optional edge overrides.
- Shutdown targets a supplier, breakdown a factory, surge an order. The final affected day is start_day + duration_days − 1, within the horizon. For shutdown or breakdown use severity in (0,1], default 1, and no multiplier. For surge use multiplier > 1 and no severity. Omit unused optional fields on writes.


## Existing jobs and event contract

```ts
type Run = {
  run_id:ID, simulation_id:ID, execution_mode:"check"|"live",
  status:"queued"|"running"|"completed"|"failed"|"cancelled",
  iteration_count:number, started_at:string|null, completed_at:string|null,
  error_code:string|null, error_message:string|null, last_sequence:number, events_url:string
}
type ExecutionEvent = {
  run_id:ID, sequence_number:number, timestamp:string, agent_name:string|null,
  event_type:string, message:string, payload:Record<string,unknown>
}
```

The backend emits run_queued, run_started and exactly one of run_completed, run_failed or run_cancelled. A queued cancellation can skip run_started. The development snapshot_checked event only confirms snapshot decoding. The backend owns IDs, sequence numbers, UTC timestamps, persistence, transport and terminal events. SSE event names match event_type. First ID is 1. No credentials, private reasoning, raw model replies or confidential prompts in public events.

**V1 payloads for the existing progress callback.** The transport accepts JSON objects. Use these keys consistently. Always send event_type and a public message (1–512 characters). agent_name is a role or null, at most 80 characters. Keep serialized payloads under 8192 bytes. The UI should tolerate extra keys and missing optional payloads.

| Events | Payload keys |
| --- | --- |
| iteration_started, iteration_completed | iteration (1–3) |
| agent_started, agent_completed | iteration, task (short string) |
| tool_started, tool_completed | iteration, tool (string), optional summary (string) |
| strategy_proposed | iteration, strategy_id, name |
| validation_failed | iteration, strategy_id when available, issues (bounded Issue array) |
| simulation_completed | iteration, strategy_id, is_feasible |
| strategy_ranked | iteration, strategy_id, rank (integer or null) |

Example SSE frame, followed by a blank line.

```text
id: 4
event: agent_started
data: {"run_id":"00000000-0000-4000-8000-000000000013","sequence_number":4,"timestamp":"2026-01-01T00:00:02Z","event_type":"agent_started","agent_name":"procurement","message":"Checking alternative suppliers.","payload":{"iteration":1,"task":"source wood"}}

```


## V1 target · actions, results and ranking

These are new contracts. Use these exact field names in fixtures and public return values. The backend owner will publish the shared Pydantic models. Until then, keep temporary types within your owned paths. Reject unknown fields, action kinds and non-finite numbers. Use JSON-compatible values only.

```ts
type Agent = "orchestrator"|"procurement"|"production"|"finance"|"logistics"
type Action =
  | {type:"purchase_material", supplier_id:ID, material_id:ID,
     quantity_per_day:number, start_day:number, end_day:number}
  | {type:"set_production_cap", factory_id:ID, daily_cap:number,
     start_day:number, end_day:number}
  | {type:"allocate_inventory", order_id:ID, priority:number,
     start_day:number, end_day:number}
type Strategy = {
  id:ID, name:string, actions:Action[], rationale:string, source_agents:Agent[]
}
type Issue = {
  code:string, field:string, message:string, day:number|null, action_index:number|null
}
type Metrics = {
  total_demand:number, total_fulfilled:number, fulfillment_percentage:number,
  final_backlog:number, gross_revenue_minor:Money, normal_procurement_cost_minor:Money,
  emergency_procurement_cost_minor:Money, operating_cost_minor:Money,
  total_cost_minor:Money, remaining_budget_minor:Money
}
type DailyResult = {
  day:number, arrivals:Units, raw_inventory:Units, finished_inventory:Units,
  production:Units, demand:Units, fulfillment:Units, backlog:Units,
  gross_revenue_minor:Money, normal_procurement_cost_minor:Money,
  emergency_procurement_cost_minor:Money, operating_cost_minor:Money,
  emergency_committed_minor:Money
}
type SimulationResult = {
  is_feasible:boolean, metrics:Metrics|null, daily_results:DailyResult[],
  validation_errors:Issue[], assumptions:string[]
}
type Candidate = {strategy:Strategy, result:SimulationResult, rank:number|null}
type RecoveryResult = {
  run_id:ID, simulation_id:ID, iteration_count:number,
  outcome:"improved"|"no_improvement"|"infeasible",
  best_strategy_id:ID|null, candidates:Candidate[], unmet_objectives:string[]
}
type Comparison = {
  simulation_id:ID, business_version:number,
  baseline:SimulationResult|null, disrupted:SimulationResult|null,
  recovery:RecoveryResult|null, selected_strategy_id:ID|null
}
```

**Field semantics**

- Purchase quantity is positive. Both endpoints of every action interval are included. Purchase dates are order dates. A production cap limits output, and an allocation changes an order's priority. Both are nonnegative. Lower priority numbers are served first. Reject overlapping conflicting overrides. Aggregate all concurrent purchases by supplier and day before checking capacity and budgets.
- For each day, arrivals and raw stock use material UUID keys. Production and finished stock use product UUID keys. Demand, fulfillment and backlog use order UUID keys. Unlisted quantities are zero. Demand means new demand, fulfillment includes backlog served, and stocks and backlog are closing balances. Costs and revenue are daily increments. Emergency committed is cumulative. Costs are booked at purchase commitment and never repeated on arrival.
- Total cost = normal procurement + emergency procurement + operating cost. Remaining budget = initial emergency budget − all emergency commitments. Gross revenue is delivered units × product price. Fulfillment is 100 × total fulfilled / total distinct demand, rounded half up to two decimals. Zero demand yields 100 and an explicit assumption. Report money in paise even for charts.
- Feasible means constraints hold. A partial recovery can be feasible. Feasible results have metrics, one row per day and no errors. For an invalid plan return false, null metrics, empty days and at least one issue. Use a dotted field path such as `actions.0.supplier_id`, zero-based action index and one-based day where applicable. Codes include INVALID_ID, INVALID_ACTION, INVALID_WINDOW, UNAVAILABLE_SUPPLIER, CAPACITY_EXCEEDED, BUDGET_EXCEEDED, STORAGE_EXCEEDED, INSUFFICIENT_STOCK, CONFLICTING_ACTIONS and UNSUPPORTED_CONFIGURATION.
- V1 defaults for empty objective and constraints are maximize total fulfilled, then minimize emergency spend. Use ascending strategy UUID as the deterministic final tie-break. Rank feasible candidates from 1 across all iterations. Infeasible entries have null rank and follow feasible ones. Compare improvement against disrupted results using the first two criteria only. No feasible candidates means infeasible. With no strict improvement return no_improvement. Both cases have null best_strategy_id. An improved but partial plan reports the remaining objective. Preserve earlier best candidates during revisions. Provider failures are job errors, never business infeasibility.


## V1 target · failure and outcome examples

This sample is a domain rejection after validating a well-formed B+C strategy against a smaller budget. The engine returns this object to the caller. It is distinct from an HTTP error or provider failure.

```json
{
  "is_feasible": false,
  "metrics": null,
  "daily_results": [],
  "validation_errors": [
    {"code":"BUDGET_EXCEEDED","field":"actions.1.quantity_per_day","message":"Committed emergency purchases exceed the available budget.","day":5,"action_index":1}
  ],
  "assumptions": ["The test budget was reduced to 6299999 paise."]
}
```

For the unmodified B+C fixture, the **metrics** portion of the successful SimulationResult is exactly the following. The complete result also needs seven daily rows. The last daily emergency_committed_minor is 6300000, while the last daily emergency_procurement_cost_minor is zero because the final order was placed on day 5.

```json
{
  "total_demand": 700, "total_fulfilled": 700, "fulfillment_percentage": 100,
  "final_backlog": 0, "gross_revenue_minor": 35000000,
  "normal_procurement_cost_minor": 0, "emergency_procurement_cost_minor": 6300000,
  "operating_cost_minor": 0, "total_cost_minor": 6300000, "remaining_budget_minor": 200000
}
```

Example of a successfully evaluated search with no valid plan. Use this outcome only after genuine evaluation, never as a substitute for a missing integration.

```json
{
  "run_id": "00000000-0000-4000-8000-000000000013",
  "simulation_id": "00000000-0000-4000-8000-000000000011",
  "iteration_count": 1, "outcome": "infeasible", "best_strategy_id": null,
  "candidates": [], "unmet_objectives": ["No eligible supplier could deliver within the horizon."]
}
```


## Shared acceptance fixture · synthetic chairs

Copy the first JSON block into a local test fixture as a **Simulation read object**. The second is a **Strategy**. These UUIDs are for isolated tests. When using the API, POST only create fields, capture generated IDs and substitute them in every reference. Read the actual business version. The example version is illustrative.

| Seven-day case | Units served / 700 | Fulfillment | Gross revenue, paise | Emergency spend, paise | Backlog |
| --- | ---: | ---: | ---: | ---: | ---: |
| Baseline, normal A | 700 | 100% | 35000000 | 0 | 0 |
| A shut down, no action | 200 | 28.57% | 10000000 | 0 | 500 |
| B only | 600 | 85.71% | 30000000 | 4800000 | 100 |
| B and C | 700 | 100% | 35000000 | 6300000 | 0 |

Opening inventory covers days 1 and 2. No outstanding shipments. Active A normally orders 100 per day for arrivals inside the horizon. A cannot supply on days 1–7 in the disrupted cases. Alternatives are available only by explicit purchase. Orders placed on days 1–5 arrive on days 3–7. For B only, keep just the first action and give that candidate its own UUID. B+C leaves 200000 paise. Operating cost is zero only for this fixture. Use these as checks, never production constants.

<details>
<summary>Copyable simulation and strategy JSON</summary>

```json
{
  "id": "00000000-0000-4000-8000-000000000011",
  "name": "Synthetic furniture shutdown",
  "business_id": "00000000-0000-4000-8000-000000000001",
  "business_version": 1,
  "status": "draft",
  "selected_strategy_id": null,
  "created_at": "2026-01-01T00:00:00Z",
  "updated_at": "2026-01-01T00:00:00Z",
  "disruption": {
    "type": "supplier_shutdown",
    "target_id": "00000000-0000-4000-8000-000000000003",
    "start_day": 1,
    "duration_days": 7,
    "severity": 1,
    "multiplier": null
  },
  "business_snapshot": {
    "business": {
      "id": "00000000-0000-4000-8000-000000000001",
      "name": "Synthetic furniture",
      "template_id": null,
      "horizon_days": 7,
      "currency": "INR",
      "emergency_budget_minor": 6500000,
      "objective": {},
      "constraints": {},
      "version": 1,
      "created_at": "2026-01-01T00:00:00Z",
      "updated_at": "2026-01-01T00:00:00Z"
    },
    "materials": [
      {
        "id": "00000000-0000-4000-8000-000000000002",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "Wood",
        "unit": "kit"
      }
    ],
    "suppliers": [
      {
        "id": "00000000-0000-4000-8000-000000000003",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "A",
        "material_id": "00000000-0000-4000-8000-000000000002",
        "capacity_per_day": 100,
        "unit_cost_minor": 10000,
        "lead_time_days": 1,
        "is_available": true,
        "is_active": true
      },
      {
        "id": "00000000-0000-4000-8000-000000000004",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "B",
        "material_id": "00000000-0000-4000-8000-000000000002",
        "capacity_per_day": 80,
        "unit_cost_minor": 12000,
        "lead_time_days": 2,
        "is_available": true,
        "is_active": false
      },
      {
        "id": "00000000-0000-4000-8000-000000000005",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "C",
        "material_id": "00000000-0000-4000-8000-000000000002",
        "capacity_per_day": 20,
        "unit_cost_minor": 15000,
        "lead_time_days": 2,
        "is_available": true,
        "is_active": false
      }
    ],
    "products": [
      {
        "id": "00000000-0000-4000-8000-000000000006",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "Chair",
        "selling_price_minor": 50000
      }
    ],
    "product_materials": [
      {
        "business_id": "00000000-0000-4000-8000-000000000001",
        "product_id": "00000000-0000-4000-8000-000000000006",
        "material_id": "00000000-0000-4000-8000-000000000002",
        "units_required": 1
      }
    ],
    "factories": [
      {
        "id": "00000000-0000-4000-8000-000000000007",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "Plant",
        "product_id": "00000000-0000-4000-8000-000000000006",
        "capacity_per_day": 100,
        "operating_cost_minor": 0
      }
    ],
    "warehouses": [
      {
        "id": "00000000-0000-4000-8000-000000000008",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "Depot",
        "storage_limit": null
      }
    ],
    "raw_inventory": [
      {
        "business_id": "00000000-0000-4000-8000-000000000001",
        "warehouse_id": "00000000-0000-4000-8000-000000000008",
        "material_id": "00000000-0000-4000-8000-000000000002",
        "quantity": 200
      }
    ],
    "finished_inventory": [
      {
        "business_id": "00000000-0000-4000-8000-000000000001",
        "warehouse_id": "00000000-0000-4000-8000-000000000008",
        "product_id": "00000000-0000-4000-8000-000000000006",
        "quantity": 0
      }
    ],
    "orders": [
      {
        "id": "00000000-0000-4000-8000-000000000009",
        "business_id": "00000000-0000-4000-8000-000000000001",
        "name": "Retail",
        "product_id": "00000000-0000-4000-8000-000000000006",
        "quantity": 100,
        "demand_type": "daily",
        "due_day": null,
        "priority": 1
      }
    ],
    "connections": []
  }
}
```

```json
{
  "id": "00000000-0000-4000-8000-000000000012",
  "name": "B and C",
  "source_agents": [
    "procurement"
  ],
  "rationale": "Cover the missing 100 daily kits from day 3.",
  "actions": [
    {
      "type": "purchase_material",
      "supplier_id": "00000000-0000-4000-8000-000000000004",
      "material_id": "00000000-0000-4000-8000-000000000002",
      "quantity_per_day": 80,
      "start_day": 1,
      "end_day": 5
    },
    {
      "type": "purchase_material",
      "supplier_id": "00000000-0000-4000-8000-000000000005",
      "material_id": "00000000-0000-4000-8000-000000000002",
      "quantity_per_day": 20,
      "start_day": 1,
      "end_day": 5
    }
  ]
}
```

</details>
