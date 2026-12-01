-- Claims desk schema for Tamarack Shoals Mutual (a fictional insurer).
-- All data is synthetic. No SSNs, no street addresses, no dates of birth;
-- phone numbers are stored already masked.

PRAGMA foreign_keys = ON;

CREATE TABLE meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE adjusters (
    adjuster_id TEXT PRIMARY KEY CHECK (adjuster_id GLOB 'ADJ-[0-9][0-9]' OR adjuster_id GLOB 'SUP-[0-9][0-9]'),
    full_name   TEXT NOT NULL,
    team        TEXT NOT NULL CHECK (team IN ('motor', 'property', 'liability', 'supervision')),
    role        TEXT NOT NULL CHECK (role IN ('adjuster', 'supervisor'))
);

CREATE TABLE policyholders (
    holder_id    TEXT PRIMARY KEY CHECK (holder_id GLOB 'H-[0-9][0-9][0-9][0-9][0-9]'),
    first_name   TEXT NOT NULL,
    last_name    TEXT NOT NULL,
    full_name    TEXT NOT NULL,
    zip          TEXT NOT NULL CHECK (length(zip) = 5),
    phone_masked TEXT NOT NULL,            -- e.g. '(***) ***-4821'; the full number is never stored
    customer_since TEXT NOT NULL           -- ISO date
);
CREATE INDEX idx_holders_name ON policyholders (last_name, first_name);
CREATE INDEX idx_holders_zip ON policyholders (zip);

CREATE TABLE policies (
    policy_number  TEXT PRIMARY KEY CHECK (policy_number GLOB 'P-[0-9][0-9][0-9][0-9][0-9]'),
    holder_id      TEXT NOT NULL REFERENCES policyholders (holder_id),
    line           TEXT NOT NULL CHECK (line IN ('motor', 'home')),
    product        TEXT NOT NULL,          -- 'Comprehensive', 'Third Party Fire & Theft', 'Homeowners'
    status         TEXT NOT NULL CHECK (status IN ('active', 'expired', 'lapsed', 'cancelled')),
    inception_date TEXT NOT NULL,          -- coverage starts on this date (inclusive)
    expiry_date    TEXT NOT NULL,          -- coverage ends at the start of this date (exclusive)
    ended_date     TEXT,                   -- lapse or cancellation date (exclusive); NULL otherwise
    source_row     INTEGER NOT NULL        -- policy_id in the insurance-datasets table it came from
);
CREATE INDEX idx_policies_holder ON policies (holder_id);

CREATE TABLE motor_details (
    policy_number     TEXT PRIMARY KEY REFERENCES policies (policy_number),
    vehicle_age       INTEGER NOT NULL,
    vehicle_group     INTEGER NOT NULL,
    vehicle_value     INTEGER NOT NULL,
    driver_age        INTEGER NOT NULL,
    driver_experience INTEGER NOT NULL,
    ncd_years         INTEGER NOT NULL,
    conviction_points INTEGER NOT NULL,
    annual_mileage    INTEGER NOT NULL,
    area              TEXT NOT NULL
);

CREATE TABLE home_details (
    policy_number      TEXT PRIMARY KEY REFERENCES policies (policy_number),
    region             TEXT NOT NULL,
    property_value     INTEGER NOT NULL,
    contents_value     INTEGER NOT NULL,
    construction_type  TEXT NOT NULL,
    flood_zone         TEXT NOT NULL,
    bedrooms           INTEGER NOT NULL,
    property_age_band  TEXT NOT NULL
);

CREATE TABLE coverages (
    policy_number TEXT NOT NULL REFERENCES policies (policy_number),
    coverage_code TEXT NOT NULL CHECK (coverage_code IN
                    ('collision', 'comprehensive', 'fire_theft', 'liability', 'dwelling', 'contents')),
    limit_amount  INTEGER NOT NULL CHECK (limit_amount > 0),
    deductible    INTEGER NOT NULL CHECK (deductible >= 0),
    PRIMARY KEY (policy_number, coverage_code)
);

-- The rules check_coverage evaluates. Product rules map (line, product, loss_type)
-- to the coverage that responds, or to an exclusion. Date and status rules are
-- listed here too so every decision cites a rule_id from this table.
CREATE TABLE coverage_rules (
    rule_id       TEXT PRIMARY KEY,
    priority      INTEGER NOT NULL,        -- lower runs first; the first matching rule decides
    kind          TEXT NOT NULL CHECK (kind IN ('term', 'status', 'product')),
    line          TEXT,                    -- NULL = any line
    product       TEXT,                    -- NULL = any product
    loss_type     TEXT,                    -- NULL = any loss type
    outcome       TEXT NOT NULL CHECK (outcome IN ('covered', 'not_covered')),
    coverage_code TEXT,                    -- the coverage that pays when outcome = 'covered'
    description   TEXT NOT NULL
);

CREATE TABLE claims (
    claim_id        TEXT PRIMARY KEY CHECK (claim_id GLOB 'CLM-[0-9][0-9][0-9][0-9]-[0-9][0-9][0-9][0-9][0-9][0-9]'),
    policy_number   TEXT NOT NULL REFERENCES policies (policy_number),
    loss_type       TEXT NOT NULL CHECK (loss_type IN ('auto_collision', 'hail', 'water_damage', 'theft', 'liability')),
    loss_date       TEXT NOT NULL,
    reported_date   TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('open', 'under_review', 'approved', 'denied', 'paid', 'closed')),
    adjuster_id     TEXT NOT NULL REFERENCES adjusters (adjuster_id),
    claimed_amount  REAL NOT NULL,          -- what the claimant asked for at first notice
    paid_to_date    REAL NOT NULL DEFAULT 0,
    reserve_amount  REAL NOT NULL DEFAULT 0, -- case reserve on open claims; 0 once settled or denied
    settled_date    TEXT,
    closed_date     TEXT,
    denial_rule_id  TEXT REFERENCES coverage_rules (rule_id),
    description     TEXT NOT NULL,
    ultimate_amount REAL NOT NULL           -- ground truth from the generator; never returned by a tool
);
CREATE INDEX idx_claims_policy ON claims (policy_number);
CREATE INDEX idx_claims_adjuster ON claims (adjuster_id);
CREATE INDEX idx_claims_status ON claims (status);

CREATE TABLE claim_payments (
    payment_id   INTEGER PRIMARY KEY,
    claim_id     TEXT NOT NULL REFERENCES claims (claim_id),
    payment_date TEXT NOT NULL,
    amount       REAL NOT NULL CHECK (amount > 0)
);
CREATE INDEX idx_payments_claim ON claim_payments (claim_id);

CREATE TABLE claim_notes (
    note_id         INTEGER PRIMARY KEY,
    claim_id        TEXT NOT NULL REFERENCES claims (claim_id),
    author_id       TEXT NOT NULL,
    created_at      TEXT NOT NULL,          -- ISO timestamp, UTC
    body            TEXT NOT NULL,
    idempotency_key TEXT UNIQUE
);
CREATE INDEX idx_notes_claim ON claim_notes (claim_id);

CREATE TABLE claim_status_history (
    history_id  INTEGER PRIMARY KEY,
    claim_id    TEXT NOT NULL REFERENCES claims (claim_id),
    from_status TEXT,
    to_status   TEXT NOT NULL,
    reason      TEXT NOT NULL,
    changed_by  TEXT NOT NULL,
    changed_at  TEXT NOT NULL
);
CREATE INDEX idx_history_claim ON claim_status_history (claim_id);

-- Simulated telematics profile per motor policy. Columns are placeholders until
-- the telematics project's column list and fitted distributions are plugged in.
CREATE TABLE driving_profiles (
    policy_number           TEXT PRIMARY KEY REFERENCES policies (policy_number),
    observed_days           INTEGER NOT NULL,
    annual_miles            REAL NOT NULL,
    pct_night_driving       REAL NOT NULL,
    pct_highway             REAL NOT NULL,
    harsh_brakes_per_100mi  REAL NOT NULL,
    rapid_accels_per_100mi  REAL NOT NULL,
    pct_time_speeding       REAL NOT NULL,
    phone_use_min_per_hr    REAL NOT NULL,
    avg_trip_miles          REAL NOT NULL
);
