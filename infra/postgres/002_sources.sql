\set ON_ERROR_STOP on
CREATE SCHEMA crm;
CREATE SCHEMA erp;
CREATE SCHEMA serving;

CREATE TABLE crm.accounts (
    id text PRIMARY KEY,
    display_name text NOT NULL,
    region text NOT NULL,
    segment text NOT NULL CHECK (segment IN ('sme', 'mid', 'enterprise')),
    status text NOT NULL CHECK (status IN ('active', 'paused', 'pending')),
    credit_vnd bigint NOT NULL CHECK (credit_vnd >= 0),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE erp.orders (
    id text PRIMARY KEY,
    account_id text NOT NULL REFERENCES crm.accounts(id) ON DELETE CASCADE,
    amount_vnd bigint NOT NULL CHECK (amount_vnd >= 0),
    status text NOT NULL CHECK (status IN ('draft', 'confirmed', 'paid')),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE erp.credit_requests (
    id text PRIMARY KEY,
    account_id text NOT NULL REFERENCES crm.accounts(id) ON DELETE CASCADE,
    requested_vnd bigint NOT NULL CHECK (requested_vnd > 0),
    reason text NOT NULL,
    status text NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'approved', 'rejected')),
    idempotency_key text NOT NULL UNIQUE,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX orders_account_id ON erp.orders(account_id);
CREATE INDEX credit_requests_account_id ON erp.credit_requests(account_id);

CREATE TABLE serving.account_features (
    account_id text PRIMARY KEY,
    credit_vnd bigint NOT NULL,
    confirmed_count bigint NOT NULL,
    confirmed_total_vnd bigint NOT NULL,
    open_request_count bigint NOT NULL,
    gold_version bigint NOT NULL
);

CREATE PUBLICATION day28_publication FOR TABLE crm.accounts, erp.orders, erp.credit_requests;
GRANT USAGE ON SCHEMA crm, erp TO cdc, mcp_reader, agent_app;
GRANT SELECT ON ALL TABLES IN SCHEMA crm, erp TO cdc, mcp_reader, agent_app;
GRANT USAGE ON SCHEMA serving TO ingest, agent_app;
GRANT SELECT ON serving.account_features TO agent_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON serving.account_features TO ingest;
GRANT INSERT ON erp.credit_requests TO agent_app;
