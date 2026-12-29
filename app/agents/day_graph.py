"""The whole day as one LangGraph: call each customer, decide, hand off, fill free slots, publish."""
import operator
import uuid
from dataclasses import dataclass
from typing import Annotated, TypedDict
from collections.abc import Callable

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agents.call_graph import run_call
from app.agents.decision import decide
from app.phone import Phone
from app.storage import db


@dataclass
class DayContext:
    phone_for: Callable[[int], Phone]                # customer id -> phone
    keep_going: Callable[[], bool] = lambda: True    # False stops before the next customer


class DayState(TypedDict, total=False):
    run_id: str
    queue: list[int]              # visit ids still to call
    fill_waiting: bool            # offer free slots to the waiting list afterwards
    visit: dict | None
    call: dict
    decision: dict
    decisions: Annotated[list[dict], operator.add]
    schedule: list[dict]


def next_customer(state: DayState, runtime: Runtime[DayContext]) -> dict:
    """Take the next booked visit. When none are left, offer a free slot to the waiting list."""
    if not runtime.context.keep_going():
        return {"visit": None}
    queue = state["queue"]
    if queue:
        return {"visit": db.get_visit(queue[0]), "queue": queue[1:]}
    visit_id = db.offer_to_next_waiting() if state["fill_waiting"] else None
    return {"visit": db.get_visit(visit_id) if visit_id else None}


def call_customer(state: DayState, runtime: Runtime[DayContext]) -> dict:
    """Agents 1 and 2, run as a subgraph."""
    visit = state["visit"]
    return {"call": run_call(state["run_id"], visit, runtime.context.phone_for(visit["customer_id"]))}


def decision_agent(state: DayState) -> dict:
    """Agent 3: decide, update the schedule in PostgreSQL and log the reason in MongoDB."""
    visit, call = state["visit"], state["call"]
    decision = decide(call["outcome"], call["note"], call["slot"], call.get("open_question"),
                      visit["source"] == "waiting_list")
    db.apply_decision(visit["visit_id"], decision, call.get("problem"), call.get("landmark"))
    record = {"run_id": state["run_id"], "visit_id": visit["visit_id"], "customer": visit["name"],
              "outcome": call["outcome"], **decision.model_dump()}
    db.save_document("decisions", record)
    return {"decision": record, "decisions": [record]}


def human_handoff(state: DayState) -> dict:
    """Put the case in the human queue. The other calls do not wait for it."""
    d, call = state["decision"], state["call"]
    db.save_document("human_queue", {
        "run_id": d["run_id"], "visit_id": d["visit_id"], "customer": d["customer"],
        "phone": state["visit"]["phone"], "do_not_call": d["outcome"] == "do_not_call",
        "priority": d["priority"], "reason": d["reason"], "status": "open",
        "transcript": call["transcript"],
    })
    return {}


def publish_schedule(state: DayState) -> dict:
    return {"schedule": db.tomorrow_schedule()}


def build_main_graph():
    g = StateGraph(DayState, context_schema=DayContext)
    for node in (next_customer, call_customer, decision_agent, human_handoff, publish_schedule):
        g.add_node(node.__name__, node)
    g.add_edge(START, "next_customer")
    g.add_conditional_edges("next_customer", lambda s: "call_customer" if s["visit"] else "publish_schedule",
                            ["call_customer", "publish_schedule"])
    g.add_edge("call_customer", "decision_agent")
    g.add_conditional_edges("decision_agent",
                            lambda s: "human_handoff" if s["decision"]["human"] else "next_customer",
                            ["human_handoff", "next_customer"])
    g.add_edge("human_handoff", "next_customer")
    g.add_edge("publish_schedule", END)
    return g.compile()


MAIN_GRAPH = build_main_graph()


def run(visit_ids: list[int], phone_for, fill_waiting: bool, name: str,
        on_step: Callable[[str, dict], None] | None = None, keep_going: Callable[[], bool] = lambda: True) -> dict:
    """Run the graph. `on_step(node, update)` is called after every node, including those inside a call."""
    start = {"run_id": f"{name}-{uuid.uuid4().hex[:6]}", "queue": visit_ids, "fill_waiting": fill_waiting,
             "decisions": []}
    final = {}
    for namespace, mode, data in MAIN_GRAPH.stream(
            start, {"run_name": name, "recursion_limit": 200, "tags": [name]},
            context=DayContext(phone_for, keep_going), stream_mode=["updates", "values"], subgraphs=True):
        if mode == "values" and not namespace:
            final = data
        elif mode == "updates" and on_step:
            for node, update in data.items():
                on_step(node, update or {})
    return final
