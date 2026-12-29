"""Agent flow with a fake model: routing, saving, scheduling and handoff."""
from types import SimpleNamespace

import pytest

from app import __main__ as cli
from app import db, llm, rag, rules
from app.main_graph import run
from app.models import CustomerReply
from app.phone import HANG_UP, ScriptedPhone
from app.seed import seed

ALL = {"problem": "not cooling", "landmark": "near bank"}


def one_call(customer, replies):
    phone = ScriptedPhone(replies)
    result = run([customer], lambda _: phone, False, "test")
    return result["decisions"][0], result


def responses(run_id):
    with db.pg() as conn:
        rows = conn.execute("SELECT result FROM call_responses WHERE run_id = %s ORDER BY id", (run_id,))
        return [r["result"] for r in rows.fetchall()]


def test_wrong_key_then_confirm_saves_both(fake_llm):
    fake_llm({"ok": ALL})
    d, result = one_call(1, ["7", "1", "ok"])
    assert (d["outcome"], d["action"], d["human"]) == ("confirmed", "keep", False)
    assert responses(d["run_id"]) == ["wrong_key", "confirm"]


def test_no_answer_is_saved_and_never_dispatched():
    d, result = one_call(2, [None, None])
    assert responses(d["run_id"]) == ["no_answer", "no_answer"]
    row = next(r for r in result["schedule"] if r["customer"] == "Vikram Singh")
    assert row["status"] == "held" and d["human"]


def test_the_human_list_survives_a_restart_and_a_reset_empties_it():
    """The list comes from the databases alone, so nothing is lost when the app stops."""
    one_call(2, [None, None])
    assert [case["customer"] for case in db.human_cases()] == ["Vikram Singh"]
    seed()
    assert db.human_cases() == []


def test_cancel_frees_the_slot():
    d, _ = one_call(3, ["2"])
    assert d["action"] == "release" and not d["human"]
    assert "09-11" in db.free_slots()


def test_not_home_overrides_confirm(fake_llm):
    fake_llm({"out": {"intent": "not_available"}})
    d, _ = one_call(3, ["1", "out"])
    assert (d["outcome"], d["action"]) == ("not_home", "release")
    assert responses(d["run_id"]) == ["confirm"]


def test_a_customer_who_confirms_can_still_name_a_better_time(fake_llm):
    fake_llm({"4 to 6 is better": {**ALL, "slot": "16-18"}})
    d, result = one_call(7, ["1", "4 to 6 is better"])
    assert (d["outcome"], result["call"]["slot"]) == ("rescheduled", "16-18")


def test_vague_time_once_then_exact_is_booked(fake_llm):
    fake_llm({"later": {**ALL, "slot": "vague"}, "2 to 4": {"slot": "14-16"}})
    d, result = one_call(4, ["3", "later", "2 to 4"])
    assert d["outcome"] == "rescheduled" and result["call"]["slot"] == "14-16"


def test_vague_twice_goes_to_human(fake_llm):
    fake_llm({"later": {"slot": "vague"}})
    d, _ = one_call(4, ["3", "later", "later"])
    assert (d["outcome"], d["action"], d["human"]) == ("unclear", "hold", True)


def test_full_slot_offers_only_free_ones(fake_llm):
    fake_llm({"11 to 1": {**ALL, "slot": "11-13"}, "4 to 6": {"slot": "16-18"}})
    d, result = one_call(7, ["3", "11 to 1", "4 to 6"])
    offer = next(t["text"] for t in result["call"]["transcript"] if "is full" in (t["text"] or ""))
    assert "14-16 or 16-18" in offer and "09-11" not in offer
    assert result["call"]["slot"] == "16-18"


def test_danger_words_work_even_if_model_is_down(monkeypatch):
    monkeypatch.setattr(llm, "extract", lambda _: pytest.fail("LLM must not be needed"))
    for reply in ("burning smell from fridge", "मशीन से जलने की बदबू", "switch se dhua nikal raha"):
        d, _ = one_call(6, ["1", reply])
        assert (d["outcome"], d["priority"]) == ("urgent", "1-urgent")


@pytest.mark.parametrize("reply, model_says, kept", [
    ("come 4 to 6", {"slot": "09-11"}, {"slot": "16-18"}),
    ("in the morning", {"slot": "09-11"}, {"slot": "vague"}),  # no hour was said
    ("there is smoke", {"danger": False}, {"danger": True}),
    ("the plug has melted", {"danger": True}, {"danger": True}),  # not on our list, and code never removes a danger
])
def test_code_checks_what_the_model_says(monkeypatch, reply, model_says, kept):
    base = {"intent": "give_details", "problem": "none", "landmark": "none", "slot": "none", "danger": False,
            "question_en": "none"}
    answer = CustomerReply(**{**base, **model_says})
    monkeypatch.setattr(llm, "_extractor", lambda: SimpleNamespace(invoke=lambda *_: answer))
    assert llm.extract(reply).model_dump() == {**base, **kept}


def test_unknown_question_keeps_visit_and_queues_human(fake_llm):
    fake_llm({"cost?": {"intent": "ask_question", "question_en": "What is the cost?"}, "ok": ALL})
    d, _ = one_call(8, ["1", "cost?", "ok"])
    assert (d["outcome"], d["action"], d["human"]) == ("confirmed", "keep", True)
    assert db.mongo().human_queue.find_one({"run_id": d["run_id"]})["status"] == "open"


def test_faq_crash_is_visible_to_the_human(fake_llm, monkeypatch):
    fake_llm({"cost?": {"intent": "ask_question", "question_en": "Cost?"}, "ok": ALL})

    def broken(*_):
        raise ImportError("numpy")
    monkeypatch.setattr(rag, "answer", broken)
    d, _ = one_call(8, ["1", "cost?", "ok"])
    assert d["human"] and "FAQ lookup failed: ImportError" in d["reason"]


def test_known_question_needs_no_human(fake_llm):
    fake_llm({"fee?": {"intent": "ask_question", "question_en": "Visit fee?"}, "ok": ALL},
             "The visit fee is Rs 299.")
    d, _ = one_call(8, ["1", "fee?", "ok"])
    assert d["action"] == "keep" and not d["human"]


def test_do_not_call_blocks_the_next_call(fake_llm):
    fake_llm({"stop": {"intent": "do_not_call"}})
    one_call(10, ["1", "stop"])
    d, result = one_call(10, ["1"])
    assert result["call"]["transcript"] == [] and responses(d["run_id"]) == []


def test_model_failure_becomes_a_handoff(monkeypatch):
    def broken(_):
        raise ConnectionError("model offline")
    monkeypatch.setattr(llm, "extract", broken)
    d, _ = one_call(1, ["1", "hello there"])
    assert (d["outcome"], d["human"]) == ("system_error", True)


def test_silence_during_details_is_bounded():
    d, _ = one_call(1, ["1"])
    assert d["outcome"] == "unclear"


def test_waiting_list_fills_free_slots_in_order(fake_llm):
    fake_llm({"ok": ALL})
    scripts = {3: ["2"], 11: ["1", "ok"], 12: [None, None], 13: ["1", "ok"], 14: ["1", "ok"]}
    result = run([3], lambda c: ScriptedPhone(scripts[c]), True, "test")
    placed = {r["customer"] for r in result["schedule"] if r["status"] == "confirmed"}
    assert placed == {"Pooja Nair", "Lakshmi Menon", "Arjun Das"}


def test_a_waiting_customer_who_declines_is_not_told_a_visit_is_cancelled():
    scripts = {3: ["2"], 11: [None, None], 12: [None, None], 13: [None, None], 14: ["2"]}
    result = run([3], lambda c: ScriptedPhone(scripts[c]), True, "test")
    assert result["call"]["transcript"][-1]["text"] == "No problem, I will not book that time. Thank you."
    assert result["decisions"][-1]["reason"] == "Freed 9 to 11 am: customer declined the offer"


@pytest.mark.parametrize("reply", ["Come Friday, 2 to 4", "परसों 9 से 11 बजे", "next week 11 to 1", "parso aana"])
def test_another_date_is_never_booked_for_tomorrow(fake_llm, monkeypatch, reply):
    monkeypatch.setattr(rules, "tomorrow_weekday", lambda: 2)  # Wednesday
    fake_llm({reply: {**ALL, "slot": "14-16"}})
    d, _ = one_call(7, ["3", reply])
    assert (d["outcome"], d["action"], d["human"]) == ("not_home", "release", True)


def test_naming_tomorrows_weekday_is_fine(fake_llm, monkeypatch):
    monkeypatch.setattr(rules, "tomorrow_weekday", lambda: 4)  # Friday
    fake_llm({"Friday 2 to 4": {**ALL, "slot": "14-16"}})
    d, _ = one_call(7, ["3", "Friday 2 to 4"])
    assert d["action"] == "keep"


def test_talking_instead_of_pressing_keys_is_bounded(fake_llm):
    fake_llm({"hello who is this": {"intent": "unclear"}})
    d, _ = one_call(1, ["hello who is this"] * 80)
    assert (d["outcome"], d["human"]) == ("wrong_key", True)


def test_question_mixed_with_details_is_not_lost(fake_llm):
    fake_llm({"both": {**ALL, "question_en": "What is the repair cost?"}})
    d, _ = one_call(8, ["1", "both"])
    assert d["action"] == "keep" and "What is the repair cost?" in d["reason"]


def test_cli_refuses_a_visit_without_a_slot(monkeypatch, capsys):
    one_call(3, ["2"])
    monkeypatch.setattr("sys.argv", ["app", "call", "3"])
    assert cli.main() == 1
    assert "seed" in capsys.readouterr().out


def test_unanswered_phone_hears_no_menu():
    d, result = one_call(2, [None, None])
    assert all(line["who"] == "customer" for line in result["call"]["transcript"])


def test_no_answer_first_then_picks_up(fake_llm):
    fake_llm({"ok": ALL})
    d, _ = one_call(2, [None, "1", "ok"])
    assert d["action"] == "keep" and responses(d["run_id"]) == ["no_answer", "confirm"]


@pytest.mark.parametrize("replies", [[HANG_UP], ["1", HANG_UP]])
def test_hanging_up_sends_the_case_to_a_human(replies):
    d, result = one_call(1, replies)
    assert (d["outcome"], d["action"], d["human"]) == ("hung_up", "hold", True)
    assert result["call"]["transcript"][-1]["who"] == "customer"  # we do not talk to a dead line


def test_menu_can_be_answered_by_voice(fake_llm):
    fake_llm({"ok": ALL})
    d, _ = one_call(1, ["yes, confirm", "ok"])
    assert d["outcome"] == "confirmed" and responses(d["run_id"]) == ["confirm"]


def test_asking_for_a_time_at_the_menu_counts_as_reschedule(fake_llm):
    fake_llm({"can we do 4 to 6": {**ALL, "slot": "16-18"}})
    d, result = one_call(7, ["can we do 4 to 6"])
    assert d["outcome"] == "rescheduled" and result["call"]["slot"] == "16-18"


def test_one_question_at_a_time_and_the_evening_one(fake_llm):
    fake_llm({"the evening one": {"slot": "vague"}, "not cooling": {"problem": "not cooling"},
              "City Mall": {"landmark": "City Mall"}})
    d, result = one_call(7, ["3", "the evening one", "not cooling", "City Mall"])
    asked = [t["text"] for t in result["call"]["transcript"] if t["who"] == "agent"][1:4]
    assert ["times" in asked[0], "problem" in asked[1], "landmark" in asked[2]] == [True] * 3
    assert result["call"]["slot"] == "16-18" and d["outcome"] == "rescheduled"


def test_customer_can_ask_several_questions(fake_llm):
    fake_llm({"fee?": {"intent": "ask_question", "question_en": "Visit fee?"}, "ok": ALL}, "Rs 299.")
    d, result = one_call(8, ["1", *["fee?"] * 5, "ok"])
    assert d["outcome"] == "confirmed"
    assert not any("did not catch" in (t["text"] or "") for t in result["call"]["transcript"])


def test_endless_questions_are_bounded(fake_llm):
    fake_llm({"fee?": {"intent": "ask_question", "question_en": "Visit fee?"}}, "Rs 299.")
    d, _ = one_call(8, ["1", *["fee?"] * 50])
    assert d["outcome"] == "unclear"


def test_steps_inside_a_call_are_reported_live(fake_llm):
    fake_llm({"ok": ALL})
    steps = []
    run([1], lambda _: ScriptedPhone(["1", "ok"]), False, "test", on_step=lambda node, update: steps.append(node))
    assert steps == ["next_customer", "calling_agent", "check_details", "detail_agent", "understand", "check_details",
                     "close_call", "call_customer", "decision_agent", "next_customer", "publish_schedule"]


def test_stopping_leaves_the_remaining_customers_uncalled(fake_llm):
    calls = []
    result = run([1, 2], lambda c: calls.append(c) or ScriptedPhone(["2"]), True, "test", keep_going=lambda: not calls)
    assert calls == [1] and len(result["decisions"]) == 1


def test_vague_time_is_told_why_we_ask_again(fake_llm):
    fake_llm({"after lunch": {"slot": "vague"}, "4 to 6": {**ALL, "slot": "16-18"}})
    d, result = one_call(4, ["3", "after lunch", "4 to 6"])
    asked = [t["text"] for t in result["call"]["transcript"] if t["who"] == "agent"]
    assert asked[2].startswith("I need an exact time.") and d["outcome"] == "rescheduled"


def test_voice_without_clear_words_is_asked_again(fake_llm):
    fake_llm({"ok": ALL})
    d, result = one_call(1, ["", "1", "ok"])
    said = [t["text"] for t in result["call"]["transcript"] if t["who"] == "agent"]
    assert said[1].startswith("Sorry, I did not catch that. Press 1") and "Hello" not in said[1]
    assert responses(d["run_id"]) == ["spoke", "confirm"] and d["outcome"] == "confirmed"


def test_picking_up_but_staying_silent_ends_politely():
    d, result = one_call(1, ["7", None, None])
    assert d["outcome"] == "no_answer" and d["human"]
    assert result["call"]["transcript"][-1]["text"].startswith("I cannot hear you")


def test_endless_questions_at_the_menu_are_bounded(fake_llm):
    fake_llm({"fee?": {"intent": "ask_question", "question_en": "Visit fee?"}}, "Rs 299.")
    d, _ = one_call(8, ["fee?"] * 50)
    assert d["outcome"] == "wrong_key"
