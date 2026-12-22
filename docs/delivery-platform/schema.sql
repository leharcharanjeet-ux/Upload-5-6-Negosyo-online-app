-- DRAFT for approval. PostgreSQL 16. Money is integer centavos, times are UTC.
-- Rules that protect a promise are enforced here, not only in app code.

-- People and access -------------------------------------------------------
CREATE TABLE users (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  role text NOT NULL CHECK (role IN ('customer','restaurant','rider','support','admin')),
  full_name text NOT NULL,
  mobile text NOT NULL UNIQUE,
  language text NOT NULL DEFAULT 'fil' CHECK (language IN ('en','fil')),
  status text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended','deleted')),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE consents (          -- privacy notice version each person accepted
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id bigint NOT NULL REFERENCES users,
  purpose text NOT NULL,         -- e.g. location_tracking, selfie_check
  notice_version text NOT NULL,
  given_at timestamptz NOT NULL DEFAULT now(),
  withdrawn_at timestamptz
);
CREATE TABLE files (             -- private photos and documents, auto-deleted
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id bigint NOT NULL REFERENCES users,
  kind text NOT NULL CHECK (kind IN ('licence','vehicle_document','selfie','plate',
    'pickup_photo','dropoff_photo','claim_photo','permit')),
  storage_key text NOT NULL UNIQUE,
  sha256 text NOT NULL,
  delete_after timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);

-- Area, prices and editable rules -----------------------------------------
CREATE TABLE zones (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name text NOT NULL UNIQUE,
  boundary jsonb NOT NULL,       -- GeoJSON polygon
  active boolean NOT NULL DEFAULT true
);
CREATE TABLE rule_sets (         -- one version = every editable setting; never edited
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  effective_from timestamptz NOT NULL UNIQUE,
  commission_bps int NOT NULL CHECK (commission_bps BETWEEN 0 AND 1200),
  trip_floor int NOT NULL CHECK (trip_floor > 0),
  free_wait_minutes int NOT NULL DEFAULT 10 CHECK (free_wait_minutes >= 0),
  wait_per_minute int NOT NULL CHECK (wait_per_minute >= 0),
  hot_max_orders int NOT NULL DEFAULT 2 CHECK (hot_max_orders BETWEEN 1 AND 2),
  hot_max_detour_min int NOT NULL DEFAULT 15 CHECK (hot_max_detour_min > 0),
  max_surge numeric(3,2) NOT NULL DEFAULT 1.30 CHECK (max_surge BETWEEN 1 AND 1.30),
  small_claim_limit int NOT NULL,
  service_fee int NOT NULL DEFAULT 0 CHECK (service_fee >= 0),
  created_by bigint NOT NULL REFERENCES users
);
CREATE TABLE zone_rates (
  rule_set_id bigint NOT NULL REFERENCES rule_sets,
  from_zone bigint NOT NULL REFERENCES zones,
  to_zone bigint NOT NULL REFERENCES zones,
  direct_price int NOT NULL CHECK (direct_price > 0),
  pooled_price int NOT NULL CHECK (pooled_price > 0),
  PRIMARY KEY (rule_set_id, from_zone, to_zone),
  CHECK (pooled_price < direct_price)
);

-- Restaurants -------------------------------------------------------------
CREATE TABLE restaurants (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  owner_id bigint NOT NULL REFERENCES users,
  name text NOT NULL,
  seller_type text NOT NULL CHECK (seller_type IN ('restaurant','carinderia','home_seller')),
  zone_id bigint NOT NULL REFERENCES zones,
  address text NOT NULL,
  lat numeric(9,6) NOT NULL,
  lng numeric(9,6) NOT NULL,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','paused','rejected'))
);
CREATE TABLE restaurant_staff (
  restaurant_id bigint NOT NULL REFERENCES restaurants,
  user_id bigint NOT NULL REFERENCES users,
  PRIMARY KEY (restaurant_id, user_id)
);

-- Riders ------------------------------------------------------------------
CREATE TABLE riders (
  user_id bigint PRIMARY KEY REFERENCES users,
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','paused','rejected')),
  licence_no text NOT NULL UNIQUE,
  licence_expiry date NOT NULL,
  courier_id_no text             -- DICT messenger ID, if the lawyer confirms it applies
);
CREATE TABLE vehicles (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rider_id bigint NOT NULL REFERENCES riders,
  plate_no text NOT NULL UNIQUE,
  registration_expiry date NOT NULL,
  active boolean NOT NULL DEFAULT true
);
CREATE TABLE rider_sessions (    -- time online; needed for income per hour
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rider_id bigint NOT NULL REFERENCES riders,
  vehicle_id bigint NOT NULL REFERENCES vehicles,
  selfie_file_id bigint REFERENCES files,
  selfie_result text NOT NULL DEFAULT 'pending'
    CHECK (selfie_result IN ('pending','passed','human_review','failed')),
  started_at timestamptz NOT NULL DEFAULT now(),
  ended_at timestamptz,
  CHECK (ended_at IS NULL OR ended_at > started_at)
);
CREATE UNIQUE INDEX one_open_session ON rider_sessions (rider_id) WHERE ended_at IS NULL;

-- Quotes and orders -------------------------------------------------------
CREATE TABLE quotes (            -- the locked price; rows never change
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  restaurant_id bigint NOT NULL REFERENCES restaurants,
  rule_set_id bigint NOT NULL REFERENCES rule_sets,
  service text NOT NULL CHECK (service IN ('direct','pooled')),
  hot_food boolean NOT NULL DEFAULT true,
  drop_zone bigint NOT NULL REFERENCES zones,
  drop_address text NOT NULL,
  drop_lat numeric(9,6) NOT NULL,
  drop_lng numeric(9,6) NOT NULL,
  distance_m int NOT NULL CHECK (distance_m BETWEEN 1 AND 5000),
  base_price int NOT NULL CHECK (base_price > 0),
  surge numeric(3,2) NOT NULL DEFAULT 1 CHECK (surge BETWEEN 1 AND 1.30),
  surge_reason text,
  delivery_price int NOT NULL,
  service_fee int NOT NULL DEFAULT 0,
  max_stops int NOT NULL,
  max_detour_min int NOT NULL,
  latest_arrival timestamptz NOT NULL,
  expires_at timestamptz NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (surge = 1 OR surge_reason IS NOT NULL),
  CHECK (delivery_price = round(base_price * surge)),
  CHECK (service = 'pooled' OR (max_stops = 1 AND max_detour_min = 0)),
  CHECK (NOT (hot_food AND service = 'pooled') OR max_stops <= 2)
);
CREATE TABLE trips (             -- one rider run carrying 1 or more orders
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rider_id bigint REFERENCES riders,
  vehicle_id bigint REFERENCES vehicles,
  status text NOT NULL DEFAULT 'searching'
    CHECK (status IN ('searching','accepted','in_progress','completed','cancelled')),
  accepted_at timestamptz,
  completed_at timestamptz,
  CHECK (status IN ('searching','cancelled') OR rider_id IS NOT NULL)
);
CREATE TABLE orders (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  public_ref text NOT NULL UNIQUE,
  quote_id bigint NOT NULL UNIQUE REFERENCES quotes,
  replaces_order_id bigint REFERENCES orders,   -- customer changed the trip
  trip_id bigint REFERENCES trips,
  booked_by bigint NOT NULL REFERENCES users,
  recipient_name text NOT NULL,
  recipient_mobile text NOT NULL,
  item_note text,
  declared_value int NOT NULL CHECK (declared_value >= 0),
  status text NOT NULL DEFAULT 'booked' CHECK (status IN ('booked','assigned','at_pickup',
    'picked_up','at_dropoff','delivered','cancelled','returned')),
  pickup_qr_hash text NOT NULL,
  delivery_code_hash text NOT NULL,
  code_attempts int NOT NULL DEFAULT 0 CHECK (code_attempts BETWEEN 0 AND 5),
  created_at timestamptz NOT NULL DEFAULT now(),
  delivered_at timestamptz,
  CHECK (status <> 'delivered' OR delivered_at IS NOT NULL)
);
CREATE INDEX orders_trip ON orders (trip_id);
CREATE TABLE trip_offers (       -- exactly what the rider saw before accepting
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  trip_id bigint NOT NULL REFERENCES trips,
  rider_id bigint NOT NULL REFERENCES riders,
  gross int NOT NULL,
  commission int NOT NULL CHECK (commission >= 0),
  floor_top_up int NOT NULL DEFAULT 0 CHECK (floor_top_up >= 0),
  net_pay int NOT NULL,
  distance_m int NOT NULL,
  stops int NOT NULL CHECK (stops >= 1),
  response text CHECK (response IN ('accepted','declined','expired')),
  offered_at timestamptz NOT NULL DEFAULT now(),
  CHECK (net_pay = gross - commission + floor_top_up)
);
CREATE UNIQUE INDEX one_acceptance ON trip_offers (trip_id) WHERE response = 'accepted';
CREATE TABLE waiting_times (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  place text NOT NULL CHECK (place IN ('pickup','dropoff')),
  arrived_at timestamptz NOT NULL,
  left_at timestamptz,
  paid_minutes int NOT NULL DEFAULT 0 CHECK (paid_minutes >= 0),
  billed_to text CHECK (billed_to IN ('restaurant','platform'))
);
CREATE TABLE handover_checks (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  kind text NOT NULL CHECK (kind IN ('plate_match','pickup_qr','pickup_photo','dropoff_photo','delivery_code')),
  passed boolean NOT NULL,
  override_reason text,          -- support staff used the fallback
  file_id bigint REFERENCES files,
  checked_at timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX one_pass_per_check ON handover_checks (order_id, kind) WHERE passed;
CREATE TABLE order_events (      -- timeline; append only
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  actor_id bigint REFERENCES users,
  event text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE location_points (   -- only during a trip; deleted after 30 days
  trip_id bigint NOT NULL REFERENCES trips,
  recorded_at timestamptz NOT NULL,
  lat numeric(9,6) NOT NULL,
  lng numeric(9,6) NOT NULL,
  PRIMARY KEY (trip_id, recorded_at)
);

-- Money -------------------------------------------------------------------
CREATE TABLE payments (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  method text NOT NULL CHECK (method IN ('gcash','maya','qrph','cash')),
  amount int NOT NULL CHECK (amount > 0),
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','paid','failed','refunded')),
  provider_ref text UNIQUE,
  idempotency_key text NOT NULL UNIQUE,         -- a double tap charges once
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE payment_webhooks (  -- provider messages; each handled once
  provider_event_id text PRIMARY KEY,
  payload jsonb NOT NULL,
  processed_at timestamptz
);
CREATE TABLE payouts (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rider_id bigint NOT NULL REFERENCES riders,
  amount int NOT NULL CHECK (amount > 0),
  transfer_fee int NOT NULL DEFAULT 0,          -- paid by us, never deducted
  status text NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed')),
  provider_ref text UNIQUE
);
CREATE TABLE ledger_entries (    -- append only; each txn_id sums to zero
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  txn_id uuid NOT NULL,
  account text NOT NULL CHECK (account IN ('cash_with_rider','provider','rider_payable',
    'restaurant_balance','customer_credit','commission','service_fee','promo','claims',
    'payment_cost','top_up_cost')),
  owner_id bigint REFERENCES users,
  order_id bigint REFERENCES orders,
  amount int NOT NULL CHECK (amount <> 0),
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ledger_txn ON ledger_entries (txn_id);
CREATE TABLE promise_credits (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  broken_promise text NOT NULL CHECK (broken_promise IN ('late','too_many_stops','too_much_detour')),
  amount int NOT NULL CHECK (amount > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (order_id, broken_promise)
);

-- Claims, penalties, audit ------------------------------------------------
CREATE TABLE claims (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  order_id bigint NOT NULL REFERENCES orders,
  opened_by bigint NOT NULL REFERENCES users,
  reason text NOT NULL CHECK (reason IN ('missing','damaged','wrong_item','not_delivered')),
  amount int NOT NULL CHECK (amount > 0),
  route text NOT NULL CHECK (route IN ('fast','manual','insurer')),
  status text NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted','needs_info',
    'with_insurer','approved','declined','paid')),
  decision_due_at timestamptz,
  decision_reason text,
  decided_by bigint REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (route <> 'fast' OR decision_due_at IS NOT NULL),
  CHECK (status <> 'declined' OR (decision_reason IS NOT NULL AND decided_by IS NOT NULL))
);
CREATE TABLE claim_files (
  claim_id bigint NOT NULL REFERENCES claims,
  file_id bigint NOT NULL REFERENCES files,
  PRIMARY KEY (claim_id, file_id)
);
CREATE TABLE penalties (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rider_id bigint NOT NULL REFERENCES riders,
  order_id bigint REFERENCES orders,
  reason text NOT NULL,
  action text NOT NULL CHECK (action IN ('warning','pause','removal')),
  issued_by bigint NOT NULL REFERENCES users,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE appeals (           -- decided by a named human
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  penalty_id bigint NOT NULL UNIQUE REFERENCES penalties,
  rider_statement text NOT NULL,
  outcome text CHECK (outcome IN ('upheld','reduced','cancelled')),
  reviewed_by bigint REFERENCES users,
  review_note text,
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK (outcome IS NULL OR (reviewed_by IS NOT NULL AND review_note IS NOT NULL))
);
CREATE TABLE audit_log (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_id bigint REFERENCES users,
  action text NOT NULL,
  target text NOT NULL,
  detail jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

-- History that must not be rewritten --------------------------------------
CREATE FUNCTION forbid_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% rows cannot be changed', TG_TABLE_NAME; END $$;
CREATE TRIGGER locked BEFORE UPDATE OR DELETE ON quotes FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER locked BEFORE UPDATE OR DELETE ON rule_sets FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER locked BEFORE UPDATE OR DELETE ON ledger_entries FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER locked BEFORE UPDATE OR DELETE ON order_events FOR EACH ROW EXECUTE FUNCTION forbid_change();
CREATE TRIGGER locked BEFORE UPDATE OR DELETE ON audit_log FOR EACH ROW EXECUTE FUNCTION forbid_change();
