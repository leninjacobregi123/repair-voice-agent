CREATE TABLE IF NOT EXISTS customers (
    id          INT PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL UNIQUE,
    language    TEXT NOT NULL,  -- a file name in data/languages, such as 'hi'
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS technicians (
    id   INT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS visits (
    id          SERIAL PRIMARY KEY,
    customer_id INT  NOT NULL REFERENCES customers(id),
    visit_date  DATE NOT NULL,
    appliance   TEXT NOT NULL,
    problem     TEXT,
    landmark    TEXT,
    source      TEXT NOT NULL CHECK (source IN ('booked', 'waiting_list')),
    status      TEXT NOT NULL DEFAULT 'booked'
        CHECK (status IN ('booked', 'confirmed', 'rescheduled', 'cancelled', 'human_review')),
    UNIQUE (customer_id, visit_date)
);

CREATE TABLE IF NOT EXISTS waiting_list (
    id          INT PRIMARY KEY,           -- also the queue order
    customer_id INT  NOT NULL REFERENCES customers(id),
    appliance   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting', 'offered', 'scheduled', 'not_scheduled'))
);

-- Every key press, silence and spoken reply to the menu.
CREATE TABLE IF NOT EXISTS call_responses (
    id         SERIAL PRIMARY KEY,
    run_id     TEXT NOT NULL,
    visit_id   INT  NOT NULL REFERENCES visits(id),
    raw_input  TEXT,                       -- NULL means nobody answered
    result     TEXT NOT NULL
        CHECK (result IN ('confirm', 'cancel', 'reschedule', 'wrong_key', 'no_answer', 'hung_up', 'spoke')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 'held' = reserved but not safe to dispatch yet. 'confirmed' = technician goes.
CREATE TABLE IF NOT EXISTS schedule (
    visit_id      INT  PRIMARY KEY REFERENCES visits(id),        -- one slot per visit
    technician_id INT  NOT NULL REFERENCES technicians(id),
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    status        TEXT NOT NULL DEFAULT 'held' CHECK (status IN ('held', 'confirmed')),
    reason        TEXT,
    UNIQUE (technician_id, visit_date, slot)                     -- no double booking
);
