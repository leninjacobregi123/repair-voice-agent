"""Double booking and the fine-tuning samples."""
import json
from concurrent.futures import ThreadPoolExecutor

import psycopg
import pytest

from app import config
from app.schemas import CustomerReply
from app.storage import db
from app.storage.seed import seed


def test_database_rejects_double_booking():
    with pytest.raises(psycopg.errors.UniqueViolation), db.pg() as conn:
        conn.execute("UPDATE schedule SET technician_id = 1, slot = '09-11' WHERE visit_id = 2")


def test_eight_callers_race_for_one_free_place():
    """16-18 has one free technician. Everyone asks at once and exactly one gets it."""
    movers = [1, 2, 3, 4, 5, 6, 7, 8]
    with ThreadPoolExecutor(8) as pool:
        won = list(pool.map(lambda v: db.reserve_slot(v, "16-18"), movers))
    assert won.count(True) == 1
    rows = db.tomorrow_schedule()
    assert len(rows) == 10 and len({(r["technician"], r["slot"]) for r in rows}) == 10


def test_reset_does_not_wait_for_a_page_that_is_reading():
    """A reset that locks whole tables would wait here. With two open pages that became a deadlock."""
    with ThreadPoolExecutor(1) as pool, db.pg() as reader:
        reader.execute("SELECT * FROM visits").fetchall()
        pool.submit(seed).result(timeout=5)
        assert len(reader.execute("SELECT * FROM schedule").fetchall()) == 10


def test_training_samples_match_the_schema():
    lines = (config.ROOT / "data" / "finetune_samples.jsonl").read_text().splitlines()
    assert len(lines) == 10
    for line in lines:
        roles = [m["role"] for m in json.loads(line)["messages"]]
        assert roles == ["system", "user", "assistant"]
        CustomerReply.model_validate_json(json.loads(line)["messages"][2]["content"], strict=True)
