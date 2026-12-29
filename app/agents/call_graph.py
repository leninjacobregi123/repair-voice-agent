"""Agents 1 and 2 as a LangGraph subgraph that handles one phone call.

calling_agent -> check_details -> detail_agent -> understand -> (answer_question) -> check_details -> close_call
The AI models only turn speech into data. Every routing choice below is plain Python.
The customer hears their own language. The agents work with the English translation.
"""
import logging
import operator
import os
import re
from dataclasses import dataclass
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app import config
from app.languages import LANGUAGES, menu_choice, menu_words, text
from app.phone import Phone
from app.storage import db
from app.understanding import rag, rules
from app.understanding.brain import understand as read_reply
from app.voice.translation import to_english

log = logging.getLogger(__name__)
KEYS = {"1": "confirm", "2": "cancel", "3": "reschedule"}
Message = tuple[str, dict]  # a sentence of the agent: its key in the language file, and the values to fill in


@dataclass
class CallContext:
    phone: Phone


class CallState(TypedDict, total=False):
    run_id: str
    visit: dict
    choice: str | None            # confirm or reschedule, once the customer has chosen
    greeted: bool                 # the customer has picked up and heard who is calling
    lead_in: str | None           # said before the next question, such as "Thank you."
    prompt: list[Message]         # what the detail agent says next
    asked_for: str | None         # what that question is about: time, problem or landmark
    heard: str | None             # latest customer input
    english: str | None           # the same in English
    slot_request: str             # slot named in the latest reply: none, vague or a slot
    offered: list[str]            # slots in our latest offer, so "the first one" makes sense
    slot: str | None              # slot currently reserved for the visit
    slot_ok: bool                 # the customer has agreed to `slot`
    problem: str | None
    landmark: str | None
    question: str | None          # question in the latest reply
    open_question: str | None     # a question the FAQ could not answer
    no_answers: int
    wrong_keys: int
    vague_count: int
    replies: int
    asked: dict[str, int]         # how often we asked for each detail
    outcome: str | None           # set once the call is over
    note: str
    transcript: Annotated[list[dict], operator.add]
    extractions: Annotated[list[dict], operator.add]


def _line(who: str, words: str | None, english: str | None) -> dict:
    """One line of the transcript. The English version is for the colleagues who read it later."""
    return {"who": who, "text": words} | ({"english": english} if english != words else {})


def _say(runtime: Runtime[CallContext], language: str, messages: list[Message], keys: list[str] = ()) -> list[dict]:
    """Speak and return the transcript line. Says nothing if the customer has hung up."""
    phone = runtime.context.phone
    if not phone.connected:
        return []
    words, english = (" ".join(text(key, lang, **values) for key, values in messages) for lang in (language, "en"))
    phone.say(words, english, list(keys))
    return [_line("agent", words, english)]


def _listen(runtime: Runtime[CallContext], language: str, hints: dict[str, list[str]] | None = None) -> dict:
    """The reply (None = silence, "" = no clear words) and its translation. Sets the outcome if the customer hung up."""
    phone = runtime.context.phone
    heard = phone.listen(hints) if phone.connected else None
    if heard is None and not phone.connected:
        return {"heard": None, "english": None, "outcome": "hung_up", "note": "customer hung up during the call"}
    return {"heard": heard, "english": to_english(heard, language) if heard and not _is_key(heard) else heard}


def _is_key(heard: str) -> bool:
    return bool(re.fullmatch(r"[\d*# ]+", heard))


# ---------- Agent 1 ----------
def _menu_result(heard: str | None, english: str | None, language: str) -> str:
    if heard is None:
        return "no_answer"
    if _is_key(heard):
        return KEYS.get(heard.strip(), "wrong_key")
    return menu_choice(heard, language) or menu_choice(english, "en") or "spoke"


def calling_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """Ring, play the menu and save whatever comes back, including no answer and wrong keys."""
    visit, lang = state["visit"], state["visit"]["language"]
    if visit["do_not_call"]:
        return {"outcome": "do_not_call", "note": "customer opted out earlier, so we did not dial"}

    kind = "waiting_" if visit["source"] == "waiting_list" else ""
    menu = [(f"{kind}options", {})]
    if not state["greeted"]:
        menu = [(f"{kind}greeting", {"name": visit["name"], "appliance": visit["appliance"], "slot": state["slot"]}), *menu]
    elif state["lead_in"]:
        menu = [(state["lead_in"], {}), *menu]
    lines, reply = [], {"heard": None, "english": None}
    answered = runtime.context.phone.dial(visit, " ".join(text(key, lang, **values) for key, values in menu))
    if answered:
        screen = LANGUAGES[lang]["screen"]
        lines = _say(runtime, lang, menu, [screen["confirm"], screen["cancel"], screen["change"]])
        reply = _listen(runtime, lang, menu_words(lang))
    heard, english = reply["heard"], reply["english"]
    result = "hung_up" if "outcome" in reply else _menu_result(heard, english, lang)
    db.save_response(state["run_id"], visit["visit_id"], heard, result)
    update = {**reply, "greeted": answered, "lead_in": "again", "asked_for": None,
              "transcript": [*lines, _line("customer", heard, english)]}

    if result == "no_answer":
        update["no_answers"] = state["no_answers"] + 1
        if update["no_answers"] >= config.MAX_NO_ANSWER:
            update |= {"outcome": "no_answer", "note": f"no answer after {config.MAX_NO_ANSWER} tries"}
    elif result == "wrong_key" or heard == "":
        update |= {"heard": None, "wrong_keys": state["wrong_keys"] + 1}
        if update["wrong_keys"] >= config.MAX_WRONG_KEY:
            update |= {"outcome": "wrong_key", "note": f"no valid choice in {config.MAX_WRONG_KEY} tries"}
        elif heard:
            update["lead_in"] = "invalid"
    elif result == "spoke":
        update["wrong_keys"] = state["wrong_keys"] + 1  # the count keeps the menu loop bounded
    elif result == "cancel":
        note = "customer declined the offer" if kind else "customer chose to cancel"
        update |= {"heard": None, "outcome": "cancelled", "note": note}
    elif result in ("confirm", "reschedule"):
        update |= {"heard": None, "choice": result, "slot_ok": result == "confirm", "lead_in": f"key_{result}"}
    return update


def after_calling(state: CallState) -> str:
    if state.get("outcome"):
        return "close_call"
    if state["heard"]:
        return "understand"
    return "check_details" if state.get("choice") else "calling_agent"


# ---------- Agent 2 ----------
def detail_agent(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """Ask the next question and wait for a free reply. During an offer of times, key 1 is the first time."""
    language, offered = state["visit"]["language"], state["offered"]
    lines = _say(runtime, language, state["prompt"], [config.SHORT_NAMES[slot] for slot in offered])
    reply = _listen(runtime, language)
    update = {**reply, "slot_request": "none", "question": None, "replies": state["replies"] + 1,
              "transcript": [*lines, _line("customer", reply["heard"], reply["english"])]}
    if reply["heard"] and _is_key(reply["heard"]):
        key = reply["heard"].strip()
        chosen = offered[int(key) - 1] if key.isdigit() and 1 <= int(key) <= len(offered) else "none"
        update |= {"heard": "", "slot_request": chosen}
    return update


def after_detail(state: CallState) -> str:
    if state.get("outcome"):
        return "close_call"
    return "understand" if state["heard"] else "check_details"


def understand(state: CallState) -> dict:
    """Turn the reply into data. Danger words are checked first, so safety works without any AI model."""
    reply, english = state["heard"], state["english"]
    if rules.is_dangerous(english, reply, state["visit"]["language"]):
        return {"outcome": "urgent", "problem": english, "note": f'safety risk reported: "{english}"',
                "extractions": [{"reply": english, "json": {"danger": True, "source": "danger word"}}]}
    try:
        data = read_reply(english, state["asked_for"])
    except Exception as error:
        if os.getenv("STRICT_ERRORS"):  # used only to produce the failed LangSmith trace
            raise
        log.exception("Understanding failed")
        return {"outcome": "system_error", "note": f"the language model failed ({type(error).__name__})"}

    if data.slot not in config.SLOTS:
        data.slot = rules.chosen_from_offer(english, state["offered"]) or data.slot
    update = {"slot_request": data.slot, "question": None if data.question_en.lower() == "none" else data.question_en,
              "extractions": [{"reply": english, "json": data.model_dump()}]}
    for field in ("problem", "landmark"):
        if (value := getattr(data, field)).lower() != "none":
            update[field] = value
    if data.danger:
        update |= {"outcome": "urgent", "note": f'safety risk reported: "{english}"'}
    elif data.intent == "do_not_call":
        db.set_do_not_call(state["visit"]["customer_id"])
        update |= {"outcome": "do_not_call", "note": f'customer opted out: "{english}"'}
    elif data.intent == "not_available":
        update |= {"outcome": "not_home", "note": f'customer said "{english}"'}
    elif not update["question"] and rules.names_other_day(english):
        update |= {"outcome": "not_home", "note": f'customer wants another day: "{english}"'}
    elif not state.get("choice"):  # still at the menu
        if data.slot != "none":
            update |= {"choice": "reschedule", "lead_in": None}  # asking for a time answers the menu as well
        elif state["wrong_keys"] >= config.MAX_WRONG_KEY:
            update |= {"outcome": "wrong_key", "note": f"no valid choice in {config.MAX_WRONG_KEY} tries"}
        elif update["question"]:
            update["lead_in"] = None  # we understood, so do not say "I did not catch that"
    return update


def after_understand(state: CallState) -> str:
    if state.get("outcome"):
        return "close_call"
    if state["question"]:  # may come together with details
        return "answer_question"
    return "check_details" if state.get("choice") else "calling_agent"


def answer_question(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """RAG. If the FAQ has no answer, say so and remember the question for a human."""
    language, open_question = state["visit"]["language"], state["question"]
    try:
        title = rag.find_answer(state["question"], state["visit"]["appliance"])
        if title:
            return {"transcript": _say(runtime, language, [(title, {})])}
    except Exception as error:  # a crash must not look like "the FAQ has no answer"
        if os.getenv("STRICT_ERRORS"):
            raise
        log.exception("FAQ lookup failed")
        open_question += f" (FAQ lookup failed: {type(error).__name__})"
    return {"open_question": open_question, "transcript": _say(runtime, language, [("faq_unknown", {})])}


def check_details(state: CallState) -> dict:
    """Reserve the requested slot, then finish or choose the next question. One question at a time."""
    visit, wanted, slot, slot_ok = state["visit"], state["slot_request"], state["slot"], state["slot_ok"]
    full = False
    update = {"lead_in": None, "offered": []}

    if wanted in config.SLOTS:
        slot_ok = wanted == slot or db.reserve_slot(visit["visit_id"], wanted)
        full = not slot_ok
        slot = wanted if slot_ok else slot
    elif wanted == "vague":
        slot_ok = False
        update["vague_count"] = state["vague_count"] + 1
        if update["vague_count"] > 1:
            return update | {"outcome": "unclear", "note": "time still vague after offering exact slots"}
    update |= {"slot": slot, "slot_ok": slot_ok}

    missing = "time" if not slot_ok else next((d for d in ("problem", "landmark") if not state.get(d)), None)
    if missing is None:
        moved = slot != visit["slot"]
        return update | {"outcome": "rescheduled" if moved else "confirmed", "note": "all details collected"}
    asked = state["asked"].get(missing, 0)
    if asked >= config.MAX_ASKS or state["replies"] >= config.MAX_REPLIES:
        return update | {"outcome": "unclear", "note": f"no clear {missing} after repeated questions"}

    if missing == "time":
        # The time they have now stays on offer, unless it is the one they wanted to leave.
        keep = [slot] if state["choice"] == "confirm" or slot != visit["slot"] else []
        update["offered"] = sorted({*db.free_slots(), *keep})
        if not update["offered"]:
            return update | {"outcome": "unclear", "note": "wants another time but tomorrow is full"}
        offer = {"slots": update["offered"]}
        prompt = [("slot_full", {"slot": wanted, **offer})] if full else [("ask_slot", offer)]
        prompt += [("press_slot", {})] if asked else []
    else:
        prompt = [(f"ask_{missing}", {"appliance": visit["appliance"]} if missing == "problem" else {})]

    lead_in = state["lead_in"]
    if state["question"]:
        asked -= 1  # they asked us something, so repeating our question is not their fault
    elif wanted == "vague":
        lead_in = "exact"
    elif missing == state["asked_for"] and not full:
        lead_in = "again"
    if wanted in config.SLOTS and not full:
        lead_in = "slot_ok"  # repeat the time, so the customer notices if we misheard it
    return update | {"asked": {**state["asked"], missing: asked + 1}, "asked_for": missing,
                     "prompt": ([(lead_in, {"slot": slot})] if lead_in else []) + prompt}


def close_call(state: CallState, runtime: Runtime[CallContext]) -> dict:
    """Say the closing message and save the full call to MongoDB."""
    visit, outcome = state["visit"], state["outcome"]
    lines = []
    if runtime.context.phone.connected:
        declined = outcome == "cancelled" and visit["source"] == "waiting_list"  # there was no visit to cancel
        closing = "waiting_cancelled" if declined else outcome
        lines = _say(runtime, visit["language"], [(closing, {"slot": state["slot"]})])
    db.save_document("calls", {
        "run_id": state["run_id"], "visit_id": visit["visit_id"], "customer": visit["name"],
        "language": visit["language"], "outcome": outcome, "transcript": state["transcript"] + lines,
        "extracted": state["extractions"],
    })
    return {"transcript": lines}


def build_call_graph():
    g = StateGraph(CallState, context_schema=CallContext)
    for node in (calling_agent, detail_agent, understand, answer_question, check_details, close_call):
        g.add_node(node.__name__, node)
    g.add_edge(START, "calling_agent")
    g.add_conditional_edges("calling_agent", after_calling,
                            ["close_call", "understand", "check_details", "calling_agent"])
    g.add_conditional_edges("detail_agent", after_detail, ["close_call", "understand", "check_details"])
    g.add_conditional_edges("understand", after_understand,
                            ["close_call", "answer_question", "check_details", "calling_agent"])
    g.add_conditional_edges("answer_question",
                            lambda s: "check_details" if s.get("choice") else "calling_agent",
                            ["check_details", "calling_agent"])
    g.add_conditional_edges("check_details", lambda s: "close_call" if s.get("outcome") else "detail_agent",
                            ["close_call", "detail_agent"])
    g.add_edge("close_call", END)
    return g.compile()


CALL_GRAPH = build_call_graph()


def run_call(run_id: str, visit: dict, phone: Phone) -> dict:
    """Run one call and return its final state."""
    start = {"run_id": run_id, "visit": visit, "slot": visit["slot"], "slot_ok": False, "slot_request": "none",
             "offered": [], "greeted": False, "lead_in": None, "asked_for": None, "question": None, "asked": {}, "replies": 0,
             "no_answers": 0, "wrong_keys": 0, "vague_count": 0, "transcript": [], "extractions": []}
    try:
        return CALL_GRAPH.invoke(start, {"run_name": f"call_visit_{visit['visit_id']}", "recursion_limit": 80},
                                 context=CallContext(phone))
    finally:
        phone.hang_up()
