"""All PostgreSQL and MongoDB access."""
from datetime import datetime, UTC
from functools import lru_cache

import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient

from app import config

SCHEMA = config.ROOT / "db" / "schema.sql"
FREE_SLOTS_SQL = """
    SELECT t.id AS technician_id, x.slot
    FROM technicians t CROSS JOIN unnest(%s::text[]) AS x(slot)
    WHERE NOT EXISTS (SELECT 1 FROM schedule s WHERE s.technician_id = t.id
                      AND s.slot = x.slot AND s.visit_date = CURRENT_DATE + 1)
    ORDER BY x.slot, t.id"""


def pg() -> psycopg.Connection:
    """New connection; `with pg() as conn` commits on success and rolls back on error."""
    return psycopg.connect(config.POSTGRES_URL, row_factory=dict_row, connect_timeout=5)


@lru_cache
def mongo():
    return MongoClient(config.MONGO_URL, serverSelectionTimeoutMS=5000)[config.MONGO_DB]


# ---------- PostgreSQL ----------
def create_tables() -> None:
    with pg() as conn:
        conn.execute(SCHEMA.read_text())


def get_visit(visit_id: int) -> dict:
    """The visit with its customer and current slot (slot is None if it has none)."""
    with pg() as conn:
        row = conn.execute(
            "SELECT v.id AS visit_id, v.appliance, v.source, c.id AS customer_id, c.name, "
            "c.phone, c.language, c.do_not_call, s.slot "
            "FROM visits v JOIN customers c ON c.id = v.customer_id "
            "LEFT JOIN schedule s ON s.visit_id = v.id WHERE v.id = %s",
            (visit_id,),
        ).fetchone()
    if row is None:
        raise ValueError(f"No visit with id {visit_id}")
    return row


def booked_visit_ids() -> list[int]:
    with pg() as conn:
        rows = conn.execute("SELECT id FROM visits WHERE source = 'booked' ORDER BY id").fetchall()
    return [r["id"] for r in rows]


def set_language(visit_id: int, language: str) -> None:
    with pg() as conn:
        conn.execute("UPDATE customers SET language = %s WHERE id = (SELECT customer_id FROM visits WHERE id = %s)",
                     (language, visit_id))


def set_do_not_call(customer_id: int) -> None:
    with pg() as conn:
        conn.execute("UPDATE customers SET do_not_call = TRUE WHERE id = %s", (customer_id,))


def save_response(run_id: str, visit_id: int, raw: str | None, result: str) -> None:
    with pg() as conn:
        conn.execute(
            "INSERT INTO call_responses (run_id, visit_id, raw_input, result) "
            "VALUES (%s, %s, %s, %s)", (run_id, visit_id, raw, result),
        )


def free_slots() -> list[str]:
    """Slot names where at least one technician is free tomorrow."""
    with pg() as conn:
        rows = conn.execute(FREE_SLOTS_SQL, (config.SLOTS,)).fetchall()
    return sorted({r["slot"] for r in rows})


def reserve_slot(visit_id: int, slot: str) -> bool:
    """Book `slot` for the visit with any free technician. False if the slot is full.

    Two callers may see the same technician as free. The UNIQUE constraint lets only one win;
    the loser gets UniqueViolation and tries the next technician. A visit that already has a
    slot is moved in the same statement, so it never holds two and never loses its old one.
    """
    with pg() as conn:
        free = conn.execute(FREE_SLOTS_SQL, ([slot],)).fetchall()
    for row in free:
        try:
            with pg() as conn:
                conn.execute(
                    "INSERT INTO schedule (visit_id, technician_id, visit_date, slot) "
                    "VALUES (%s, %s, CURRENT_DATE + 1, %s) ON CONFLICT (visit_id) DO UPDATE "
                    "SET technician_id = EXCLUDED.technician_id, slot = EXCLUDED.slot",
                    (visit_id, row["technician_id"], slot),
                )
            return True
        except psycopg.errors.UniqueViolation:
            continue
    return False


def offer_to_next_waiting() -> int | None:
    """Give the first free slot to the first waiting customer. Returns the new visit id."""
    slots = free_slots()
    if not slots:
        return None
    with pg() as conn:
        row = conn.execute(
            "UPDATE waiting_list SET status = 'offered' WHERE id = (SELECT id FROM waiting_list "
            "WHERE status = 'waiting' ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED) "
            "RETURNING customer_id, appliance"
        ).fetchone()
        if row is None:
            return None
        visit_id = conn.execute(
            "INSERT INTO visits (customer_id, visit_date, appliance, source) "
            "VALUES (%s, CURRENT_DATE + 1, %s, 'waiting_list') RETURNING id",
            (row["customer_id"], row["appliance"]),
        ).fetchone()["id"]
    reserve_slot(visit_id, slots[0])
    return visit_id


def apply_decision(visit_id: int, decision, problem: str | None, landmark: str | None) -> None:
    """Write the decision to the visit, the schedule and the waiting list in one transaction."""
    with pg() as conn:
        visit = conn.execute(
            "UPDATE visits SET status = %s, problem = %s, landmark = %s WHERE id = %s "
            "RETURNING source, customer_id",
            (decision.visit_status, problem, landmark, visit_id),
        ).fetchone()
        if decision.action == "release":
            conn.execute("DELETE FROM schedule WHERE visit_id = %s", (visit_id,))
        else:
            status = "confirmed" if decision.action == "keep" else "held"
            conn.execute("UPDATE schedule SET status = %s, reason = %s WHERE visit_id = %s",
                         (status, decision.reason, visit_id))
        if visit["source"] == "waiting_list":
            conn.execute("UPDATE waiting_list SET status = %s WHERE customer_id = %s",
                         ("scheduled" if decision.action == "keep" else "not_scheduled",
                          visit["customer_id"]))


def tomorrow_schedule() -> list[dict]:
    with pg() as conn:
        return conn.execute((config.ROOT / "db" / "tomorrow_schedule.sql").read_text()).fetchall()


def board() -> dict:
    """What the live page shows: tomorrow's visits, the technicians and the waiting list."""
    with pg() as conn:
        visits = conn.execute(
            "SELECT v.id, c.id AS customer_id, c.name, c.language, c.do_not_call, v.appliance, v.problem, v.landmark, v.source, v.status, "
            "s.slot, s.technician_id, s.status AS slot_status, s.reason FROM visits v "
            "JOIN customers c ON c.id = v.customer_id LEFT JOIN schedule s ON s.visit_id = v.id "
            "WHERE v.visit_date = CURRENT_DATE + 1 ORDER BY v.id").fetchall()
        technicians = conn.execute("SELECT id, name FROM technicians ORDER BY id").fetchall()
        waiting = conn.execute(
            "SELECT c.name, w.appliance, w.status FROM waiting_list w JOIN customers c ON c.id = w.customer_id "
            "ORDER BY w.id").fetchall()
    return {"visits": visits, "technicians": technicians, "waiting": waiting}


# ---------- MongoDB ----------
def save_document(collection: str, doc: dict) -> None:
    """Insert into calls, decisions or human_queue."""
    mongo()[collection].insert_one({**doc, "created_at": datetime.now(UTC)})


def human_cases() -> list[dict]:
    """Open cases for a human since the last reset, urgent ones first. A reset empties call_responses."""
    with pg() as conn:
        runs = [r["run_id"] for r in conn.execute("SELECT DISTINCT run_id FROM call_responses")]
    cases = mongo().human_queue.find({"status": "open", "run_id": {"$in": runs}},
                                     {"_id": 0, "customer": 1, "priority": 1, "reason": 1})
    return list(cases.sort([("priority", 1), ("created_at", -1)]))
