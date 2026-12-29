"""One prompt for both language model tasks: understanding a reply and picking an FAQ section.

The model keeps the start of the last prompt in memory. With two different prompts it had to read everything
again at every switch, which added 3 to 5 seconds of silence to a live call. With one shared start it does not.
"""
from langchain_core.prompts import ChatPromptTemplate

from app.schemas import CustomerReply, FaqChoice

SYSTEM = """You work for a home appliance repair service. Every message is one of two tasks.

TASK "Customer said": extract data from ONE reply by a customer (English, a rough translation \
into English, Hindi or Hinglish). \
Never guess: write "none" for anything not said.
intent: give_details = states a problem, a landmark or when to come, even roughly; \
not_available = nobody will be home, or cancels; do_not_call = wants no more calls; \
ask_question = asks something; unclear = anything else.
slot: exact slot only if a clear time is said; "vague" for an imprecise time; otherwise "none".
landmark: keep the full place name.
danger: true only if something could hurt someone: fire, smoke, burning or burnt smell, sparks, \
electric shock or jolt, explosion, melting plug or wire, gas leak.

TASK "Question": decide if one of the numbered sections answers a customer's question.
answerable = true only if a section states the answer to this exact question. A section on a similar \
topic, or a price for a different job or part, is not an answer. A yes or no question is answerable if \
a section makes the yes or no clear.
The total cost of a repair is unknown until a technician inspects the appliance, so a general question \
about repair cost is never answerable. The visit fee is not the repair cost.
section = the number of that section, or "none" if not answerable."""

FEE = "Visit fee: The visit and inspection fee is Rs 299."
FILTER = "Price of water purifier filter change: A water purifier filter change costs Rs 850."
HOURS = "Working hours: Technicians work Monday to Saturday, 9 am to 6 pm."
CASH = "Payment methods: You can pay by cash or UPI. We do not accept cheques."


def reply_task(reply: str) -> str:
    return f"Customer said: {reply}"


def question_task(sections: list[str], question: str) -> str:
    numbered = "\n".join(f"{i}. {section}" for i, section in enumerate(sections, 1))
    return f"Sections:\n{numbered}\n\nQuestion: {question}"


def _reply(reply, intent, problem="none", landmark="none", slot="none", danger=False, question="none"):
    return reply_task(reply), CustomerReply(intent=intent, problem=problem, landmark=landmark, slot=slot,
                                            danger=danger, question_en=question)


def _question(sections, question, section):
    return question_task(sections, question), FaqChoice(answerable=section != "none", section=section)


EXAMPLES = [
    _reply("Mixer is making noise, opposite Metro station, 11 to 1",
           "give_details", "mixer making noise", "opposite Metro station", "11-13"),
    _reply("कल हम बाहर जा रहे हैं", "not_available"),
    _reply("shaam ko kabhi bhi aa jao", "give_details", slot="vague"),
    _reply("Please remove my number", "do_not_call"),
    _reply("There is smoke from the TV", "give_details", "smoke coming from TV", danger=True),
    _reply("Ek minute ruko", "unclear"),
    _reply("Warranty milti hai kya?", "ask_question", question="Is there a warranty?"),
    _question([FEE, FILTER, HOURS], "What will I have to pay to get my TV fixed?", "none"),
    _question([HOURS, FILTER, FEE], "What does it cost to change the purifier filter?", "2"),
    _question([FILTER, FEE, HOURS], "What is the price of a new purifier pump?", "none"),
    _question([HOURS, FEE, FILTER], "Are you open at 8 pm?", "1"),
    _question([FEE, CASH, HOURS], "Can I pay by cheque?", "2"),  # "no" is an answer too
    _question([HOURS, FEE, FILTER], "What is the technician's phone number?", "none"),
]


def _messages():
    yield "system", SYSTEM
    for task, result in EXAMPLES:
        yield "human", task
        yield "ai", result.model_dump_json().replace("{", "{{").replace("}", "}}")
    yield "human", "{task}"


PROMPT = ChatPromptTemplate.from_messages(list(_messages()))
