# ChainReaction — repository instructions and project context

## 1. Project overview

ChainReaction is an agentic AI business-disruption simulator and decision-support web application. It builds a virtual manufacturing business, simulates hypothetical disruptions, and uses AI agents to propose, test, revise, and rank recovery strategies. Its differentiator is mathematically validated recovery, not a chatbot or a crisis-prediction model.

Target: a 30-hour AI agent hackathon prototype, with a polished UI/UX, live interactive demonstration, and a public AWS deployment. Keep the prototype feasible and inexpensive. All business templates are synthetic; label them accordingly. Do not claim real-world forecast accuracy or execute real purchases, deliveries, or business changes.

## 2. User flow and screens

1. Open dashboard; create or select a demo business (guest workspace acceptable).
2. Choose a preconfigured business template or configure a business manually. Start with furniture; electronics and clothing are stretch templates. CSV import is optional.
3. View and edit the digital twin: suppliers, factory, warehouse, customers, and connections. Configure capacity, inventory, material requirements, demand, costs, lead times, and budgets.
4. Run a normal baseline simulation.
5. Introduce a disruption: supplier shutdown (first priority), demand surge, or factory breakdown.
6. Run the disrupted scenario without recovery and visualize consequences.
7. Launch AI recovery and view live agent execution events, tool calls, proposals, validation errors, and iteration progress.
8. Compare baseline, no-intervention, and candidate recovery strategies using computed metrics.
9. Select a strategy and apply it only to the simulated scenario after user approval. Save results; report export is optional.

Primary UI: dashboard, business template/create screen, digital twin editor, crisis sandbox, agent command center, strategy comparison. Use a clean responsive product interface, interactive graph, and charts; do not make chat the primary UX.

## 3. Technology and deployment constraints

- Frontend: React + TypeScript + Tailwind CSS, React Flow for graphs, Recharts for charts.
- Backend: Python + FastAPI; REST and Server-Sent Events (SSE) for live agent updates.
- AI: Groq API (free plan where possible), LangGraph, tool calling / validated structured outputs. No AWS Bedrock, no local LLM, no GPU. Choose a currently available Groq model supporting needed features via environment configuration, not hardcoded assumptions.
- Engine: lightweight deterministic Python; NetworkX for dependency graphs if helpful. SimPy and OR-Tools are optional, not required for MVP. Avoid heavy ML packages.
- Database: SQLite with persistent storage; isolate user/guest workspaces and enforce ownership on endpoints.
- Deployment: one AWS EC2 t3.micro (2 vCPU, 1 GiB RAM), preferably Mumbai, Ubuntu Server 24.04 LTS, Nginx, one Uvicorn worker, systemd, EBS (~10 GiB), optional ~2 GiB swap. Build frontend locally, serve static assets through Nginx, proxy `/api` and SSE to FastAPI. Use HTTPS for public deployment; domain/certificate arrangements are not yet decided. Configure CPU credits in Standard mode if appropriate. Actual AWS credit eligibility and Groq rate limits must be verified by the team.
- No Bedrock, DynamoDB, S3, Lambda, Amplify, Redis, PostgreSQL, or container infrastructure required. Do not expose the Groq key in frontend code. Use `.env` locally and server-side environment variables; commit only `.env.example` with placeholders. Never commit secrets or confidential datasets.
- Limit concurrent recovery jobs and LLM calls; handle 429s with bounded retry/backoff and timeouts. Keep a deterministic demo scenario usable when Groq is unavailable, visibly labeled as non-live AI if a scripted replay is offered.

## 4. Business data and shared contracts

Use typed Pydantic backend schemas and matching TypeScript types. Agree on contracts before implementation. Minimum fields:

- Business: ID, name, simulation horizon, currency (INR), emergency procurement budget, objective/constraints.
- Supplier: ID, name, material ID, capacity/day, unit cost, lead time (days), availability, active/alternative status.
- Product: ID, name, selling price, bill of materials (material ID -> units per product).
- Factory: ID, product ID, production capacity/day, unit operating cost.
- Warehouse: ID, raw material and finished product inventory, optional storage limit.
- Customer/order: ID, product ID, quantity or daily demand, due day, priority.
- Edges: source ID, target ID, material/product and optional capacity/lead time/cost.
- Disruption: type, target ID, start day, duration, severity or multiplier.
- Strategy: ID, proposed typed actions, rationale, source agent IDs.
- Action examples: schedule material purchase (supplier, material, quantity/day, order start/end), adjust production schedule (factory, daily cap), allocate inventory (customer, priority). Only allow implemented action types and configured IDs.
- Simulation result: per-day time series (deliveries, raw/finished inventory, production, demand, fulfillment, backlog, revenue, costs, emergency procurement commitments), totals, feasibility, validation errors and assumptions.
- SSE events: run ID, sequence number, timestamp, agent name, event type, concise message, structured payload. Display decision summaries and tool outcomes, not hidden chain-of-thought.

Establish contracts for business JSON, disruptions, actions, engine input/output, API and SSE before parallel implementation. The existing repository structure is unknown; inspect it first and preserve established conventions.

## 5. Deterministic simulation engine

Implement `simulate(business, disruption=None, strategy=None)` as a pure/reproducible function operating on a copy of the input. Day-based discrete simulation is sufficient. Use consistent integer quantities and money in integer minor units or Decimal. Record assumptions explicitly.

For each day: apply disruption and arrivals; update raw materials; bound manufacturing by capacity and available bill-of-materials inputs; consume materials; update finished inventory; fulfill new and backlogged orders by deterministic priority; record costs, revenue, inventory, commitments and backlog. Schedule shipments respecting lead time and availability. Check both daily supplier capacity and outstanding purchasing commitments; distinguish procurement budget from other operating costs. Enforce nonnegative inventory and quantities, physical capacity and configured financial constraints. Define whether end-of-horizon commitments count (recommended: count all committed purchases). Avoid double-counting baseline purchases or backlogged demand. Compare strategies against identical initial state and horizon; never mutate baseline data.

Validate action schema, references, capacity, lead time, stock, budget and timing. Reject invalid actions or infeasible plans with structured reasons. Rank feasible strategies according to user objective (e.g. maximize fulfillment then minimize emergency procurement cost; use stable tie-breaking). A feasible recovery may be partial; report infeasibility or no improvement when appropriate. The LLM must not invent financial or production metrics.

### Furniture demo fixture (synthetic)

A factory produces chairs: 100/day capacity, 100/day demand, 200 raw wood kits initially, zero finished stock, one kit per chair, ₹500 selling price, ₹65,000 emergency procurement budget. Normal supplier A: 100 kits/day, ₹100/kit, 1-day lead. Alternatives B: 80/day, ₹120, 2-day lead; C: 20/day, ₹150, 2-day lead. Alternatives are inactive unless explicitly ordered. Disruption: A unavailable on days 1–7. Assume no outstanding baseline shipments in this disrupted example, orders placed day 1 arrive day 3 for alternatives, and recurring purchases are placed only for arrivals within horizon (days 1–5 order dates); deliveries to customers can happen same day as production. Set operating cost separately; gross revenue is not profit.

Expected seven-day regression outcomes: no recovery: 200 units / 28.57% fulfillment / ₹100,000 gross revenue; B only: 600 / 85.71% / ₹300,000, emergency cost ₹48,000; B+C: 700 / 100% / ₹350,000, emergency cost ₹63,000. Treat these as tests derived from these explicit assumptions, not hardcoded output. Baseline must also be simulated, not manually fabricated.

## 6. Agent architecture (five AI roles + deterministic tools)

All five logical agents can share one Groq-hosted model. They are not separate local model processes. They have scoped prompts, state, tools, and validated outputs. Keep specialist calls minimal to fit free API limits. Agents return actionable proposals and short rationale; backend tools compute facts.

1. Main Orchestrator (COO): receives business state, baseline/disruption results, objective and constraints. Identifies affected entities using graph tools, plans tasks, delegates to relevant specialists, combines compatible proposals, handles conflicts and feeds validation/simulation results back into the next iteration. Tools: get_business_state, analyze_dependencies, run_simulation, compare_strategies; delegation through LangGraph nodes. Final output: ranked validated plans with evidence.
2. Procurement: determines material shortage and selects available configured suppliers; compares price, capacity and lead times. Tools: find_suppliers, check_supplier_capacity, calculate_procurement_cost, estimate_delivery_time. Output: purchase schedules. Never invent supplier IDs or live market data.
3. Production: uses inventory and material arrival projections to find bottlenecks and propose production schedules. Tools: get_production_capacity, get_material_requirements, calculate_max_output, generate_production_schedule. Output: daily production limits/schedules constrained by actual materials and capacity.
4. Finance: reviews candidate strategies and their computed costs, revenue, margin where defined, emergency budget and remaining funds. Tools: calculate_total_cost, calculate_revenue, estimate_profit, validate_budget. Output: feasibility review and suggested changes. Deterministic budget validator, not LLM approval, is authoritative.
5. Logistics: examines finished stock, demand, priorities and backlog; proposes order allocation. Tools: get_inventory, get_pending_orders, allocate_inventory, estimate_delivery_delays. Output: allocation priorities and delivery plan. No real-world route optimization for MVP.

### Orchestration workflow

- Compute baseline and disrupted results first; identify affected entities and shortages.
- Orchestrator chooses relevant tasks. Run independent specialists concurrently only if quotas permit; otherwise sequentially. Pass upstream proposals to downstream agents when dependencies require it (e.g. procurement -> production -> logistics and finance).
- Merge proposed typed actions into candidate strategies. Do not blindly combine conflicting actions.
- Validate structural and business constraints; execute each candidate on a separate copy of business state.
- Feed actual metrics and validation errors back to specialists/orchestrator. Generate revised candidates if objectives are unmet and improvement remains possible.
- Bound execution to at most 3 recovery iterations and 5 candidates per iteration, plus configurable API-call, time, and token budgets. Stop early when the target is met, no improvement is possible, or limits are reached.
- Rank feasible candidates deterministically; return best available plan, alternatives, and any unmet objectives. Require human approval for applying a plan to the simulated business. No external actions.
- Stream observable lifecycle events and tool results via SSE. If a model response is malformed, use validated parsing and a bounded correction attempt; fail gracefully.

Shared graph state should include business ID/data, disruption, objective, baseline and disrupted results, tasks, proposals, candidates, validation errors, simulation results, iteration count, limits, best strategy and status.

## 7. Suggested team ownership (assumption: four members)

- Member 1 (Vitthal, proposed): AI agents, LangGraph, Groq integration, scoped tools, orchestration, rate-limit handling.
- Member 2: simulation engine, business schemas, synthetic data, disruption handling, validators, deterministic tests.
- Member 3: complete frontend and UI/UX, graph editor, scenario sandbox, charts, agent command center.
- Member 4: FastAPI, SQLite, REST/SSE, integration, guest/auth isolation, AWS EC2 deployment and security.

Proposed structure if starting fresh: `frontend/`, `backend/agents/`, `backend/tools/`, `backend/simulation/`, `backend/datasets/`, `backend/api/`, `backend/database/`, `backend/main.py`, `schemas/`, `deployment/`, `tests/`, `README.md`. Adapt to actual repo rather than reorganizing without approval. Keep teammate-owned files untouched unless a shared interface change is agreed.

## 8. Priorities and acceptance criteria

P0: one furniture template, digital twin visualization/configuration, supplier shutdown, correct deterministic baseline/disruption/recovery simulation, five logical AI roles with genuine tool execution, strategy comparison, public AWS deployment. Live execution status should be included in P0 if possible to demonstrate agency.
P1: editable graph, demand surge and factory breakdown, richer analytics, other templates, persistent run history.
P2: CSV import, full authentication, PDF report export, advanced animations. Guest mode still needs isolated workspaces and resource limits.

Exclude ERP, real-world supplier discovery, real purchases, payment integrations, live market predictions, arbitrary multi-factory complexity, and elaborate cloud architecture. Keep dependencies minimal. Deploy a skeleton early, integrate engine and agents early, reserve final hours for end-to-end tests and demo.

Required verification: regression fixture above, impossible budget, unavailable supplier, invalid IDs/action types, capacity violation, inventory cannot go negative, disruption timing, recovery that cannot fully succeed, Groq failure/429, SSE reconnect or graceful polling fallback. Confirm UI reflects computed results, not hardcoded demo values. Document setup, API environment variables, assumptions, commands and deployment steps.

## 9. Working instructions for Codex

- First inspect the repo (`git status`, directory structure, README, dependency manifests, existing code) without changing files. Report what exists, missing components, and discrepancies with this brief.
- Do not assume the repository is empty or that any implementation has already been completed. Do not reset/revert others' changes, overwrite uncommitted work, commit, push, deploy, or perform paid cloud actions without explicit user direction.
- Propose shared contracts and an incremental implementation plan before broad edits. Confirm ownership with the user. Work on the specific assigned task, not the entire project at once.
- Prefer small, testable changes. Use existing tooling and conventions; do not introduce unnecessary frameworks. After a coding task, report files changed, tests actually run, results, blockers and next steps.
- Treat this document as the project brief, not evidence that features already exist. If an instruction conflicts with an actual user decision, follow the latest explicit user instruction and update the relevant documentation when requested.
