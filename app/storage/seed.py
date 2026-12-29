"""Mock data: 3 technicians, 10 booked visits, 4 waiting customers. Phone numbers are fake."""
from app.storage import db

TECHNICIANS = [(1, "Amit"), (2, "Bala"), (3, "Chitra")]

# id, name, language, appliance, technician, slot.  09-11 and 11-13 are full on purpose.
BOOKED = [
    (1, "Asha Rao", "en", "washing machine", 1, "09-11"),
    (2, "Vikram Singh", "hi", "fridge", 2, "09-11"),
    (3, "Neha Gupta", "en", "microwave", 3, "09-11"),
    (4, "Ravi Kumar", "en", "air conditioner", 1, "11-13"),
    (5, "Sunita Devi", "hi", "water purifier", 2, "11-13"),
    (6, "John Mathew", "en", "fridge", 3, "11-13"),
    (7, "Fatima Khan", "en", "television", 1, "14-16"),
    (8, "Deepak Joshi", "en", "air conditioner", 2, "14-16"),
    (9, "Meena Iyer", "ta", "washing machine", 1, "16-18"),
    (10, "Karan Mehta", "en", "microwave", 2, "16-18"),
]
WAITING = [
    (11, "Pooja Nair", "ml", "fridge"),
    (12, "Imran Ali", "ur", "washing machine"),
    (13, "Lakshmi Menon", "en", "television"),
    (14, "Arjun Das", "bn", "air conditioner"),
]


def seed() -> None:
    """Create the tables if needed and reset PostgreSQL to the mock data."""
    db.create_tables()
    with db.pg() as conn:
        # Not TRUNCATE: it locks whole tables, which once caused a deadlock with a page that was reading them.
        conn.execute("LOCK TABLE customers IN SHARE ROW EXCLUSIVE MODE")  # two resets take turns, readers go on
        for table in ("schedule", "call_responses", "waiting_list", "visits", "technicians", "customers"):
            conn.execute(f"DELETE FROM {table}")
        conn.execute("ALTER SEQUENCE visits_id_seq RESTART")  # booked visits are always 1 to 10
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO technicians VALUES (%s, %s)", TECHNICIANS)
            cur.executemany(
                "INSERT INTO customers (id, name, phone, language) VALUES (%s, %s, %s, %s)",
                [(r[0], r[1], f"+91-00000-000{r[0]:02d}", r[2]) for r in BOOKED + WAITING],
            )
            for cid, _, _, appliance, tech, slot in BOOKED:
                cur.execute(
                    "INSERT INTO visits (customer_id, visit_date, appliance, source) "
                    "VALUES (%s, CURRENT_DATE + 1, %s, 'booked') RETURNING id",
                    (cid, appliance),
                )
                cur.execute(
                    "INSERT INTO schedule (visit_id, technician_id, visit_date, slot) "
                    "VALUES (%s, %s, CURRENT_DATE + 1, %s)",
                    (cur.fetchone()["id"], tech, slot),
                )
            cur.executemany(
                "INSERT INTO waiting_list (id, customer_id, appliance) VALUES (%s, %s, %s)",
                [(i, r[0], r[3]) for i, r in enumerate(WAITING, 1)],
            )
