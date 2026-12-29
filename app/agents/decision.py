"""Agent 3's rules: call outcome in, decision with a one-line reason out. No LLM and no database."""
from app.config import SLOT_NAMES
from app.schemas import Decision


def decide(outcome: str, note: str, slot: str, open_question: str | None, from_waiting_list: bool) -> Decision:
    """
    keep    = technician goes            release = slot is free for someone else
    hold    = slot stays reserved, but nobody is sent until a human decides
    """
    when = SLOT_NAMES[slot]
    if outcome in ("confirmed", "rescheduled"):
        reason = f"Customer {'confirmed' if outcome == 'confirmed' else 'chose'} {when}"
        if open_question:
            reason += f'; a human must answer: "{open_question}"'
        return Decision(action="keep", visit_status=outcome, human=bool(open_question), reason=reason)

    if outcome == "cancelled":
        return Decision(action="release", visit_status="cancelled", human=False,
                        reason=f"Freed {when}: {note}")

    if outcome == "not_home":
        return Decision(action="release", visit_status="cancelled", human=True,
                        reason=f"Freed {when}, a human must agree a new date: {note}")

    # no_answer, wrong_key, hung_up, unclear, urgent, do_not_call, system_error: a human decides.
    # A waiting customer never owned the slot, so it goes to the next person instead of being held.
    urgent = outcome == "urgent"
    action = "release" if from_waiting_list else "hold"
    what = "Urgent" if urgent else "Needs a human"
    where = "slot offered to the next person" if from_waiting_list else f"{when} held, technician not sent"
    return Decision(action=action, visit_status="human_review", human=True,
                    priority="1-urgent" if urgent else "2-normal", reason=f"{what}: {note}; {where}")
