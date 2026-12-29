"""Data shapes shared by the agents."""
from typing import Literal

from pydantic import BaseModel, Field


class CustomerReply(BaseModel):
    """What the LLM extracts from one customer reply.

    "none" is used instead of null because small local models handle it far more reliably.
    """

    intent: Literal["give_details", "not_available", "do_not_call", "ask_question", "unclear"]
    problem: str = Field(description="appliance problem in English, or none")
    landmark: str = Field(description="address landmark, or none")
    slot: Literal["none", "vague", "09-11", "11-13", "14-16", "16-18"]
    danger: bool = Field(description="fire, smoke, burning smell, sparks, electric shock or gas leak")
    question_en: str = Field(description="customer's question in English, or none")


class FaqChoice(BaseModel):
    """Whether the FAQ answers the question, and which retrieved section does."""

    answerable: bool = Field(description="true only if a section states the answer to this exact question")
    section: Literal["none", "1", "2", "3"]


class Decision(BaseModel):
    """What the decision agent does with one visit."""

    action: Literal["keep", "hold", "release"]
    visit_status: Literal["confirmed", "rescheduled", "cancelled", "human_review"]
    human: bool
    priority: Literal["1-urgent", "2-normal"] = "2-normal"
    reason: str
