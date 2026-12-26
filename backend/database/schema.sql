BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY, user_id TEXT NOT NULL UNIQUE REFERENCES users ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE IF NOT EXISTS businesses (
    id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces ON DELETE CASCADE,
    name TEXT NOT NULL, template_id TEXT, horizon_days INTEGER NOT NULL CHECK(horizon_days > 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    emergency_budget_minor INTEGER NOT NULL CHECK(emergency_budget_minor >= 0),
    objective_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(objective_json)),
    constraints_json TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(constraints_json)),
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;
CREATE INDEX IF NOT EXISTS business_owner ON businesses(workspace_id);

CREATE TABLE IF NOT EXISTS materials (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, unit TEXT NOT NULL, UNIQUE(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS suppliers (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, material_id TEXT NOT NULL,
    capacity_per_day INTEGER NOT NULL CHECK(capacity_per_day >= 0),
    unit_cost_minor INTEGER NOT NULL CHECK(unit_cost_minor >= 0),
    lead_time_days INTEGER NOT NULL CHECK(lead_time_days >= 0),
    is_available INTEGER NOT NULL CHECK(is_available IN (0,1)),
    is_active INTEGER NOT NULL CHECK(is_active IN (0,1)),
    FOREIGN KEY(business_id,material_id) REFERENCES materials(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, selling_price_minor INTEGER NOT NULL CHECK(selling_price_minor >= 0),
    UNIQUE(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS product_materials (
    business_id TEXT NOT NULL, product_id TEXT NOT NULL, material_id TEXT NOT NULL,
    units_required INTEGER NOT NULL CHECK(units_required > 0),
    PRIMARY KEY(product_id,material_id),
    FOREIGN KEY(business_id,product_id) REFERENCES products(business_id,id) ON DELETE CASCADE,
    FOREIGN KEY(business_id,material_id) REFERENCES materials(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS factories (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, product_id TEXT NOT NULL,
    capacity_per_day INTEGER NOT NULL CHECK(capacity_per_day >= 0),
    operating_cost_minor INTEGER NOT NULL CHECK(operating_cost_minor >= 0),
    FOREIGN KEY(business_id,product_id) REFERENCES products(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS warehouses (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, storage_limit INTEGER CHECK(storage_limit >= 0),
    UNIQUE(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS raw_inventory (
    business_id TEXT NOT NULL, warehouse_id TEXT NOT NULL, material_id TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity >= 0), PRIMARY KEY(warehouse_id,material_id),
    FOREIGN KEY(business_id,warehouse_id) REFERENCES warehouses(business_id,id) ON DELETE CASCADE,
    FOREIGN KEY(business_id,material_id) REFERENCES materials(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS finished_inventory (
    business_id TEXT NOT NULL, warehouse_id TEXT NOT NULL, product_id TEXT NOT NULL,
    quantity INTEGER NOT NULL CHECK(quantity >= 0), PRIMARY KEY(warehouse_id,product_id),
    FOREIGN KEY(business_id,warehouse_id) REFERENCES warehouses(business_id,id) ON DELETE CASCADE,
    FOREIGN KEY(business_id,product_id) REFERENCES products(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS customer_orders (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, product_id TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity > 0),
    demand_type TEXT NOT NULL CHECK(demand_type IN ('daily','once')),
    due_day INTEGER CHECK(due_day > 0), priority INTEGER NOT NULL,
    FOREIGN KEY(business_id,product_id) REFERENCES products(business_id,id)
) STRICT;

-- The entity service must resolve polymorphic endpoints within the business.
CREATE TABLE IF NOT EXISTS connections (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    source_id TEXT NOT NULL, target_id TEXT NOT NULL, source_type TEXT NOT NULL, target_type TEXT NOT NULL,
    material_id TEXT, product_id TEXT, capacity INTEGER CHECK(capacity >= 0),
    lead_time_days INTEGER CHECK(lead_time_days >= 0), cost_minor INTEGER CHECK(cost_minor >= 0),
    FOREIGN KEY(business_id,material_id) REFERENCES materials(business_id,id),
    FOREIGN KEY(business_id,product_id) REFERENCES products(business_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS simulations (
    id TEXT PRIMARY KEY, business_id TEXT NOT NULL REFERENCES businesses ON DELETE CASCADE,
    name TEXT NOT NULL, business_version INTEGER NOT NULL,
    business_snapshot_json TEXT NOT NULL CHECK(json_valid(business_snapshot_json)),
    disruption_json TEXT CHECK(json_valid(disruption_json)), status TEXT NOT NULL,
    selected_strategy_id TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(id,selected_strategy_id) REFERENCES strategies(simulation_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS recovery_runs (
    id TEXT PRIMARY KEY, simulation_id TEXT NOT NULL REFERENCES simulations ON DELETE CASCADE,
    status TEXT NOT NULL, iteration_count INTEGER NOT NULL DEFAULT 0,
    execution_mode TEXT NOT NULL, error_code TEXT, error_message TEXT,
    started_at TEXT, completed_at TEXT, UNIQUE(simulation_id,id)
) STRICT;

CREATE TABLE IF NOT EXISTS strategies (
    id TEXT PRIMARY KEY, simulation_id TEXT NOT NULL, recovery_run_id TEXT NOT NULL,
    name TEXT NOT NULL, actions_json TEXT NOT NULL CHECK(json_valid(actions_json)),
    rationale TEXT NOT NULL, source_agents_json TEXT NOT NULL CHECK(json_valid(source_agents_json)),
    rank INTEGER, is_feasible INTEGER NOT NULL CHECK(is_feasible IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(simulation_id,id),
    FOREIGN KEY(simulation_id,recovery_run_id) REFERENCES recovery_runs(simulation_id,id) ON DELETE CASCADE
) STRICT;

CREATE TABLE IF NOT EXISTS simulation_results (
    id TEXT PRIMARY KEY, simulation_id TEXT NOT NULL REFERENCES simulations ON DELETE CASCADE,
    strategy_id TEXT, result_type TEXT NOT NULL CHECK(result_type IN ('baseline','disrupted','recovery')),
    metrics_json TEXT NOT NULL CHECK(json_valid(metrics_json)),
    daily_results_json TEXT NOT NULL CHECK(json_valid(daily_results_json)),
    is_feasible INTEGER NOT NULL CHECK(is_feasible IN (0,1)),
    validation_errors_json TEXT NOT NULL CHECK(json_valid(validation_errors_json)),
    assumptions_json TEXT NOT NULL CHECK(json_valid(assumptions_json)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK((result_type='recovery') = (strategy_id IS NOT NULL)),
    FOREIGN KEY(simulation_id,strategy_id) REFERENCES strategies(simulation_id,id) ON DELETE CASCADE
) STRICT;

CREATE TABLE IF NOT EXISTS execution_events (
    id INTEGER PRIMARY KEY, recovery_run_id TEXT NOT NULL REFERENCES recovery_runs ON DELETE CASCADE,
    sequence_number INTEGER NOT NULL, agent_name TEXT, event_type TEXT NOT NULL, message TEXT NOT NULL,
    payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(recovery_run_id,sequence_number)
) STRICT;
PRAGMA user_version=1;
COMMIT;
