-- Munshi target PostgreSQL schema (baseline draft)
-- Barcode support intentionally excluded. Review against the live schema before applying.
-- Requires PostgreSQL 15+ and pgvector extension.
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE shops (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text NOT NULL,
  timezone text NOT NULL DEFAULT 'Asia/Kolkata', currency_code char(3) NOT NULL DEFAULT 'INR',
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','closed')),
  phone text, address text, gstin text, owner_whatsapp text,
  default_reorder_level numeric(14,3) NOT NULL DEFAULT 0 CHECK (default_reorder_level >= 0),
  confirm_quantity_above integer NOT NULL DEFAULT 50 CHECK (confirm_quantity_above > 0),
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), auth_subject text UNIQUE,
  email text, phone text, display_name text NOT NULL,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (email IS NOT NULL OR phone IS NOT NULL OR auth_subject IS NOT NULL)
);
CREATE TABLE shop_memberships (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  user_id uuid NOT NULL REFERENCES users(id), role text NOT NULL,
  permissions jsonb NOT NULL DEFAULT '{}'::jsonb,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','invited','disabled')),
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(shop_id,user_id), UNIQUE(shop_id,id)
);

CREATE TABLE categories (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid REFERENCES shops(id),
  parent_id uuid REFERENCES categories(id), name text NOT NULL,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(shop_id,id)
);
CREATE TABLE products (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  name text NOT NULL, brand text, manufacturer_name text, variant text,
  product_code text, category_id uuid, subcategory_id uuid,
  size_value numeric(14,4), size_unit text, base_unit text NOT NULL,
  description text, current_selling_price numeric(14,2),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive','archived')),
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id),
  FOREIGN KEY(shop_id,category_id) REFERENCES categories(shop_id,id),
  FOREIGN KEY(shop_id,subcategory_id) REFERENCES categories(shop_id,id),
  CHECK (size_value IS NULL OR size_value > 0),
  CHECK (current_selling_price IS NULL OR current_selling_price >= 0)
);
CREATE UNIQUE INDEX uq_products_shop_code ON products(shop_id,product_code) WHERE product_code IS NOT NULL;
CREATE INDEX ix_products_shop_name ON products(shop_id,lower(name));
CREATE TABLE product_aliases (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, alias text NOT NULL, normalized_alias text NOT NULL,
  language text, source text NOT NULL DEFAULT 'owner', created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id) ON DELETE CASCADE,
  UNIQUE(shop_id,normalized_alias)
);
CREATE TABLE product_price_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, old_price numeric(14,2), new_price numeric(14,2) NOT NULL,
  effective_at timestamptz NOT NULL, changed_by uuid REFERENCES users(id), source text,
  approval_id uuid, created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  CHECK (new_price >= 0), CHECK (old_price IS NULL OR old_price >= 0)
);

CREATE TABLE customers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  name text NOT NULL, phone text, email text, address text, customer_type text,
  phone_consent_at timestamptz,
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','inactive')),
  notes text, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id)
);
CREATE TABLE customer_credit_policies (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  customer_id uuid NOT NULL, policy_type text NOT NULL CHECK(policy_type IN ('none','weekly','monthly')),
  limit_amount numeric(14,2) NOT NULL CHECK(limit_amount >= 0),
  period_timezone text NOT NULL DEFAULT 'Asia/Kolkata', effective_from timestamptz NOT NULL,
  effective_to timestamptz, approved_by uuid REFERENCES users(id), status text NOT NULL DEFAULT 'active',
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,customer_id) REFERENCES customers(shop_id,id),
  CHECK(effective_to IS NULL OR effective_to > effective_from)
);
CREATE TABLE customer_requests (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  customer_id uuid, requested_product_text text NOT NULL, resolved_product_id uuid,
  quantity numeric(14,3), unit text, status text NOT NULL DEFAULT 'open'
    CHECK(status IN ('open','waiting','available','fulfilled','cancelled')),
  requested_at timestamptz NOT NULL DEFAULT now(), fulfilled_at timestamptz, notes text,
  FOREIGN KEY(shop_id,customer_id) REFERENCES customers(shop_id,id),
  FOREIGN KEY(shop_id,resolved_product_id) REFERENCES products(shop_id,id),
  CHECK(quantity IS NULL OR quantity > 0)
);

CREATE TABLE suppliers (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  name text NOT NULL, contact_person text, phone text, email text, address text,
  tax_business_identifier text, payment_terms text, credit_period_days integer,
  credit_limit numeric(14,2), status text NOT NULL DEFAULT 'active', notes text,
  created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id), CHECK(credit_period_days IS NULL OR credit_period_days >= 0),
  CHECK(credit_limit IS NULL OR credit_limit >= 0)
);
CREATE TABLE supplier_products (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  supplier_id uuid NOT NULL, product_id uuid NOT NULL, supplier_product_name text,
  supplier_product_code text, quoted_price numeric(14,2), currency_code char(3) NOT NULL DEFAULT 'INR',
  moq numeric(14,3), lead_time_days integer, availability_status text,
  last_verified_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,supplier_id) REFERENCES suppliers(shop_id,id),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  UNIQUE(shop_id,id), UNIQUE(shop_id,supplier_id,product_id), CHECK(quoted_price IS NULL OR quoted_price >= 0),
  CHECK(moq IS NULL OR moq > 0), CHECK(lead_time_days IS NULL OR lead_time_days >= 0)
);
CREATE TABLE supplier_product_price_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  supplier_product_id uuid NOT NULL, price numeric(14,2) NOT NULL CHECK(price >= 0),
  unit text NOT NULL, observed_at timestamptz NOT NULL, effective_at timestamptz,
  source_type text NOT NULL, source_ref text, verification_status text NOT NULL DEFAULT 'unverified',
  FOREIGN KEY(shop_id,supplier_product_id) REFERENCES supplier_products(shop_id,id)
);

CREATE TABLE stock_locations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  name text NOT NULL, location_type text NOT NULL DEFAULT 'storage', status text NOT NULL DEFAULT 'active',
  created_at timestamptz NOT NULL DEFAULT now(), UNIQUE(shop_id,id), UNIQUE(shop_id,name)
);
CREATE TABLE purchase_bills (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  supplier_id uuid NOT NULL, bill_number text, bill_date date NOT NULL, due_date date,
  currency_code char(3) NOT NULL DEFAULT 'INR', subtotal numeric(14,2) NOT NULL,
  discount_total numeric(14,2) NOT NULL DEFAULT 0, tax_total numeric(14,2) NOT NULL DEFAULT 0,
  grand_total numeric(14,2) NOT NULL, payment_terms_snapshot text,
  status text NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','posted','cancelled','reversed')),
  source_document_ref text, created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id), FOREIGN KEY(shop_id,supplier_id) REFERENCES suppliers(shop_id,id),
  CHECK(subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND grand_total >= 0),
  CHECK(due_date IS NULL OR due_date >= bill_date)
);
CREATE UNIQUE INDEX uq_purchase_bill_number ON purchase_bills(shop_id,supplier_id,bill_number) WHERE bill_number IS NOT NULL;
CREATE TABLE purchase_bill_lines (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  purchase_bill_id uuid NOT NULL, product_id uuid NOT NULL, supplier_product_id uuid,
  description_snapshot text NOT NULL, quantity numeric(14,3) NOT NULL, unit text NOT NULL,
  unit_cost numeric(14,4) NOT NULL, discount numeric(14,2) NOT NULL DEFAULT 0,
  tax numeric(14,2) NOT NULL DEFAULT 0, line_total numeric(14,2) NOT NULL,
  received_quantity numeric(14,3) NOT NULL DEFAULT 0,
  FOREIGN KEY(shop_id,purchase_bill_id) REFERENCES purchase_bills(shop_id,id),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  FOREIGN KEY(shop_id,supplier_product_id) REFERENCES supplier_products(shop_id,id),
  UNIQUE(shop_id,id),
  CHECK(quantity > 0 AND received_quantity >= 0 AND received_quantity <= quantity),
  CHECK(unit_cost >= 0 AND discount >= 0 AND tax >= 0 AND line_total >= 0)
);
CREATE TABLE inventory_balances (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, location_id uuid NOT NULL, quantity numeric(14,3) NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  FOREIGN KEY(shop_id,location_id) REFERENCES stock_locations(shop_id,id),
  UNIQUE(shop_id,product_id,location_id), CHECK(quantity >= 0)
);
CREATE TABLE stock_batches (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, supplier_id uuid, purchase_bill_line_id uuid,
  supplier_lot_number text, received_at timestamptz NOT NULL DEFAULT now(), expiry_date date,
  received_quantity numeric(14,3) NOT NULL, remaining_quantity numeric(14,3) NOT NULL,
  unit text NOT NULL, unit_cost_snapshot numeric(14,4), location_id uuid NOT NULL,
  status text NOT NULL DEFAULT 'active',
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  FOREIGN KEY(shop_id,supplier_id) REFERENCES suppliers(shop_id,id),
  FOREIGN KEY(shop_id,purchase_bill_line_id) REFERENCES purchase_bill_lines(shop_id,id),
  FOREIGN KEY(shop_id,location_id) REFERENCES stock_locations(shop_id,id),
  UNIQUE(shop_id,id), CHECK(received_quantity > 0),
  CHECK(remaining_quantity >= 0 AND remaining_quantity <= received_quantity),
  CHECK(unit_cost_snapshot IS NULL OR unit_cost_snapshot >= 0)
);
CREATE TABLE stock_movements (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, batch_id uuid, from_location_id uuid, to_location_id uuid,
  movement_type text NOT NULL CHECK(movement_type IN ('opening','receipt','sale','transfer','adjustment','damage','expiry','return','reversal')),
  quantity numeric(14,3) NOT NULL CHECK(quantity > 0), unit text NOT NULL,
  source_type text, source_id uuid, reason text, actor_id uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  FOREIGN KEY(shop_id,batch_id) REFERENCES stock_batches(shop_id,id),
  FOREIGN KEY(shop_id,from_location_id) REFERENCES stock_locations(shop_id,id),
  FOREIGN KEY(shop_id,to_location_id) REFERENCES stock_locations(shop_id,id)
);
CREATE TABLE sales_bills (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  customer_id uuid, bill_number text NOT NULL, bill_date timestamptz NOT NULL DEFAULT now(),
  subtotal numeric(14,2) NOT NULL, discount_total numeric(14,2) NOT NULL DEFAULT 0,
  tax_total numeric(14,2) NOT NULL DEFAULT 0, grand_total numeric(14,2) NOT NULL,
  currency_code char(3) NOT NULL DEFAULT 'INR', payment_status text NOT NULL DEFAULT 'unpaid',
  bill_status text NOT NULL DEFAULT 'draft' CHECK(bill_status IN ('draft','posted','cancelled','reversed')),
  created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id), UNIQUE(shop_id,bill_number),
  FOREIGN KEY(shop_id,customer_id) REFERENCES customers(shop_id,id),
  CHECK(subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND grand_total >= 0)
);
CREATE TABLE sales_bill_lines (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  sales_bill_id uuid NOT NULL, product_id uuid NOT NULL, product_name_snapshot text NOT NULL,
  product_code_snapshot text, quantity numeric(14,3) NOT NULL, unit text NOT NULL,
  selling_price_snapshot numeric(14,4) NOT NULL, discount numeric(14,2) NOT NULL DEFAULT 0,
  tax numeric(14,2) NOT NULL DEFAULT 0, line_total numeric(14,2) NOT NULL,
  FOREIGN KEY(shop_id,sales_bill_id) REFERENCES sales_bills(shop_id,id),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  UNIQUE(shop_id,id),
  CHECK(quantity > 0 AND selling_price_snapshot >= 0 AND discount >= 0 AND tax >= 0 AND line_total >= 0)
);
CREATE TABLE stock_batch_allocations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  batch_id uuid NOT NULL, sales_bill_line_id uuid NOT NULL, quantity numeric(14,3) NOT NULL,
  unit_cost_snapshot numeric(14,4), allocated_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,batch_id) REFERENCES stock_batches(shop_id,id),
  FOREIGN KEY(shop_id,sales_bill_line_id) REFERENCES sales_bill_lines(shop_id,id),
  CHECK(quantity > 0), CHECK(unit_cost_snapshot IS NULL OR unit_cost_snapshot >= 0)
);

CREATE TABLE payments (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  counterparty_type text NOT NULL CHECK(counterparty_type IN ('customer','supplier')),
  customer_id uuid, supplier_id uuid, direction text NOT NULL CHECK(direction IN ('in','out')),
  amount numeric(14,2) NOT NULL CHECK(amount > 0), currency_code char(3) NOT NULL DEFAULT 'INR',
  method text NOT NULL, paid_at timestamptz NOT NULL, reference text,
  status text NOT NULL DEFAULT 'posted' CHECK(status IN ('draft','posted','reversed')),
  recorded_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id),
  FOREIGN KEY(shop_id,customer_id) REFERENCES customers(shop_id,id),
  FOREIGN KEY(shop_id,supplier_id) REFERENCES suppliers(shop_id,id),
  CHECK ((counterparty_type='customer' AND customer_id IS NOT NULL AND supplier_id IS NULL AND direction='in') OR
         (counterparty_type='supplier' AND supplier_id IS NOT NULL AND customer_id IS NULL AND direction='out'))
);
CREATE TABLE payment_allocations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  payment_id uuid NOT NULL, sales_bill_id uuid, purchase_bill_id uuid,
  allocated_amount numeric(14,2) NOT NULL CHECK(allocated_amount > 0),
  allocated_at timestamptz NOT NULL DEFAULT now(), created_by uuid REFERENCES users(id),
  FOREIGN KEY(shop_id,payment_id) REFERENCES payments(shop_id,id),
  FOREIGN KEY(shop_id,sales_bill_id) REFERENCES sales_bills(shop_id,id),
  FOREIGN KEY(shop_id,purchase_bill_id) REFERENCES purchase_bills(shop_id,id),
  CHECK ((sales_bill_id IS NOT NULL AND purchase_bill_id IS NULL) OR
         (sales_bill_id IS NULL AND purchase_bill_id IS NOT NULL))
);
CREATE TABLE settlement_receipts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  payment_id uuid NOT NULL, receipt_number text NOT NULL, generated_at timestamptz NOT NULL DEFAULT now(),
  content_snapshot jsonb NOT NULL, share_status text,
  FOREIGN KEY(shop_id,payment_id) REFERENCES payments(shop_id,id), UNIQUE(shop_id,receipt_number)
);

CREATE TABLE capital_entries (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  entry_type text NOT NULL CHECK(entry_type IN ('opening','contribution','withdrawal','expense')),
  amount numeric(14,2) NOT NULL CHECK(amount >= 0 AND (entry_type='opening' OR amount>0)),
  reason text NOT NULL, category text, occurred_at timestamptz NOT NULL DEFAULT now(),
  actor_id uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,id)
);
CREATE UNIQUE INDEX uq_capital_entries_shop_opening ON capital_entries(shop_id) WHERE entry_type='opening';
CREATE INDEX ix_capital_entries_shop_occurred ON capital_entries(shop_id,occurred_at);

CREATE TABLE reminders (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  linked_entity_type text, linked_entity_id uuid, reason text NOT NULL, due_at timestamptz NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','snoozed','completed','cancelled')),
  snoozed_until timestamptz, completed_at timestamptz, created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE reminder_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  reminder_id uuid NOT NULL REFERENCES reminders(id), action text NOT NULL,
  previous_state jsonb, new_state jsonb, actor_id uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE sales_targets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  period_type text NOT NULL CHECK(period_type IN ('weekly','monthly')), starts_on date NOT NULL,
  ends_on date NOT NULL, target_amount numeric(14,2) NOT NULL CHECK(target_amount >= 0),
  created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  CHECK(ends_on >= starts_on)
);

CREATE TABLE price_sources (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid REFERENCES shops(id),
  source_type text NOT NULL, name text NOT NULL, official_domain text, feed_ref text,
  trust_level text, status text NOT NULL DEFAULT 'active'
);
CREATE TABLE price_observations (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, supplier_id uuid, source_id uuid NOT NULL REFERENCES price_sources(id),
  manufacturer_name_snapshot text, observed_price numeric(14,2) NOT NULL CHECK(observed_price >= 0),
  unit text NOT NULL, observed_at timestamptz NOT NULL, effective_at timestamptz,
  verification_status text NOT NULL DEFAULT 'unverified', source_reference text, raw_document_ref text,
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  FOREIGN KEY(shop_id,supplier_id) REFERENCES suppliers(shop_id,id)
);
CREATE TABLE approval_proposals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  proposal_type text NOT NULL, entity_type text NOT NULL, entity_id uuid NOT NULL,
  payload_json jsonb NOT NULL, payload_hash text NOT NULL, status text NOT NULL DEFAULT 'pending'
    CHECK(status IN ('pending','approved','rejected','expired','committed','cancelled')),
  created_by uuid REFERENCES users(id), expires_at timestamptz, approved_by uuid REFERENCES users(id),
  approved_at timestamptz, committed_at timestamptz, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE approval_decisions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  proposal_id uuid NOT NULL REFERENCES approval_proposals(id), decision text NOT NULL
    CHECK(decision IN ('approved','rejected')), actor_id uuid REFERENCES users(id),
  decided_at timestamptz NOT NULL DEFAULT now(), comment text, proposal_version_hash text NOT NULL
);
CREATE TABLE price_proposals (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  product_id uuid NOT NULL, current_selling_price numeric(14,2), proposed_selling_price numeric(14,2) NOT NULL,
  observation_id uuid NOT NULL REFERENCES price_observations(id), rationale text,
  status text NOT NULL DEFAULT 'pending', expires_at timestamptz,
  created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(),
  FOREIGN KEY(shop_id,product_id) REFERENCES products(shop_id,id),
  CHECK(proposed_selling_price >= 0), CHECK(current_selling_price IS NULL OR current_selling_price >= 0)
);

CREATE TABLE audit_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  actor_id uuid REFERENCES users(id), event_type text NOT NULL, entity_type text NOT NULL,
  entity_id uuid NOT NULL, description text, before_state jsonb, after_state jsonb,
  metadata jsonb NOT NULL DEFAULT '{}'::jsonb, correlation_id uuid,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_audit_events_shop_created ON audit_events(shop_id,created_at DESC);
CREATE TABLE idempotency_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  idempotency_key text NOT NULL, operation_type text NOT NULL, request_hash text NOT NULL,
  result_ref text, status text NOT NULL DEFAULT 'processing', created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,idempotency_key)
);
CREATE TABLE import_jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  module text NOT NULL, file_name text NOT NULL, format text NOT NULL CHECK(format IN ('csv','xlsx')),
  contract_version text NOT NULL, status text NOT NULL DEFAULT 'uploaded', row_counts jsonb,
  created_by uuid REFERENCES users(id), created_at timestamptz NOT NULL DEFAULT now(), committed_at timestamptz
);
CREATE TABLE import_rows (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  import_job_id uuid NOT NULL REFERENCES import_jobs(id), row_number integer NOT NULL,
  raw_data jsonb NOT NULL, normalized_data jsonb, validation_status text NOT NULL,
  errors jsonb, committed_entity_type text, committed_entity_id uuid,
  UNIQUE(shop_id,import_job_id,row_number)
);
CREATE TABLE export_jobs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  module text NOT NULL, format text NOT NULL CHECK(format IN ('csv','xlsx')),
  view_config jsonb, filters jsonb, sort jsonb, visible_columns jsonb,
  status text NOT NULL DEFAULT 'queued', artifact_ref text, created_by uuid REFERENCES users(id),
  created_at timestamptz NOT NULL DEFAULT now(), completed_at timestamptz
);
CREATE TABLE conversation_sessions (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  actor_id uuid REFERENCES users(id), channel text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(),
  ended_at timestamptz
);
CREATE TABLE conversation_turns (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  session_id uuid NOT NULL REFERENCES conversation_sessions(id), direction text NOT NULL,
  transcript text, language text, intent_name text, confidence numeric(5,4),
  extracted_slots jsonb, status text, created_at timestamptz NOT NULL DEFAULT now(),
  CHECK(confidence IS NULL OR (confidence >= 0 AND confidence <= 1))
);
CREATE TABLE ai_execution_logs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid REFERENCES shops(id),
  provider text NOT NULL, model text, operation text NOT NULL, latency_ms integer,
  status text NOT NULL, error_code text, metadata jsonb, created_at timestamptz NOT NULL DEFAULT now()
);
-- Example dimension 384; change to the chosen embedding model's output dimension before migration.
CREATE TABLE embedding_records (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(), shop_id uuid NOT NULL REFERENCES shops(id),
  entity_type text NOT NULL, entity_id uuid NOT NULL, embedding_model text NOT NULL,
  embedding_version text NOT NULL, embedding vector(384) NOT NULL,
  source_text_hash text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE(shop_id,entity_type,entity_id,embedding_model,embedding_version)
);
CREATE INDEX ix_embedding_records_hnsw ON embedding_records USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ix_embedding_records_shop_entity ON embedding_records(shop_id,entity_type,entity_id);

-- IMPORTANT: enforce shop ownership in services and preferably RLS policies as a second boundary.
-- Cross-row allocation caps (payment total, bill outstanding), stock/batch reconciliation,
-- append-only audit enforcement, and transactional approval checks belong in service transactions
-- plus database triggers/constraints where appropriate; CHECK constraints alone cannot enforce aggregates.
