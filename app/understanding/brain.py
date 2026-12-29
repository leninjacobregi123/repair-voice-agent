"""Turn an English reply into data. There are two brains with the same result:

small  cuts the reply into parts and compares each part with example sentences (data/examples.json). The closest
       example tells what the part is: a problem, a landmark, a question and so on. Works on a very small device.
llm    asks a language model in Ollama (llm.py).

Exact times and danger words are always read by plain code (rules.py).
"""
import json
import re
from functools import lru_cache

from langchain_core.documents import Document
from langchain_core.vectorstores import InMemoryVectorStore
from langsmith import traceable

from app import config
from app.schemas import CustomerReply
from app.understanding import llm, rules
from app.understanding.embeddings import LocalEmbeddings

PLACE = r"near|opposite|behind|beside|next to|close to|in front of|across from|adjacent to|(?:in|from) the vicinity of"
PLACES = (r"bank|temple|church|mosque|station|stop|stand|school|college|hospital|clinic|mall|market|park|hotel|cinema"
          r"|theat(?:er|re)|office|bridge|shop|store|junction|circle|gate|tower")
WHEN = r"between|from|after|before|at|in|on|by|around|any|some|early|late|tomorrow|only"
# A new part starts at a full stop, and before words that usually begin a new piece of information.
CUT = re.compile(
    r"[.,;?!]+|:(?!\d)|(?<!\bnot)(?<!n't)\s(?=(?:(?:and|but|so|then|please) )*(?:"
    rf"(?:{PLACE})|(?:my|our) (?:house|home|address|place)|(?:come|send someone) (?:{WHEN}|{PLACE})"
    r"|where (?:the|there|my|it)|how (?:much|long|many)|what|when (?:will|is|are|do|can)|can (?:i|you|he|we)|do you|is there (?:a|an|any)|are you|will (?:you|he|i)"
    r")\b)|\s(?:and|but|so)\s(?=(?:it|i|we|the|there|no|nobody|is|are)\b)"
    r"|(?<!problem)(?<!problems)(?<!issue)(?<!issues)(?<!trouble)(?<!wrong)\s(?=with (?:no|a|the)\b)"  # "a problem with the door" is one
)
# A translation may say "it does not cool at SBI Bank" or "come to the metro station". Both name a landmark. "I am at" does not.
AT_PLACE = re.compile(r"(?<!\bam)(?<!\bbe)(?<!\bis)(?<!\bare)(?<!\bgo)(?<!going)(?<!'m)(?<!'re)(?:^| )(?:come (?:to|by|at)|at|on|by) "
                      rf"(?=(?:the |a )?(?:(?!{PLACE})[\w'.]+ ){{0,3}}(?:{PLACES})\b)")
ASKS = re.compile(r"^(?:how|what|who|which|where|why|when (?:will|is|are|do|does|can)"
                  r"|(?:does|did|is|are|will|may|do)\b(?! not\b) \S+ \S+)\b|\b(?:cost(?:s|ly)?|price|charges|fees?|expensive)\b")
NEAR = re.compile(rf"^(?:(?:my|our|the) )?(?:(?:house|home|flat|shop|it|we|i)\b.{{0,8}} )?(?:{PLACE})\b")
KNOW_WHAT = re.compile(r"\b(know|sure)(?: exactly| for sure| yet)? (?:what|when|if|how|whether)\b")  # "I don't know when" asks nothing
REQUEST = re.compile(r"^(?:can|could|would)\b")  # "can you cancel it" is no question, "can i pay by card" is
# Two kinds of reply end the visit or block the number. To an embedding model "I am at home" looks much like "I am not at
# home", so these two only count if one of their own words was really said, and "do not cancel" is not one of them.
# The most common sentences are read by a plain rule.
NOT_HOME = re.compile(r"(?:\b(?:i|we)\b.{0,12}(?:\bnot|n't|\bnever)|\bnobody|\bno one)"
                      r"(?: (?:really|will|is|going|to|be|at|in|my|the|available|there))* (?:home|house)\b")
NO_CALLS = re.compile(r"\b(?:do not|don't|never|stop)\b.{0,12}\bcall(?:s|ing)?\b(?: me| us| here| this number| again|$)"
                      r"(?!.*\b(?:before|after|until|now|today|tomorrow|at|in|on)\b)")
MUST_SAY = {
    "not_available": r"\b(?:not?|nobody|none|cannot|cancel\w*|away|out|outside|leaving|locked|closed|travel\w*|going|go|gone|village"
                     r"|another|other|next|later|already|sold|bought|repaired|fixed|postpone)\b|n't\b",
    "do_not_call": r"\b(?:not?|never|stop|delete|remove|block)\b|n't\b|\boff\b",
    "question": r"\b(?:how|what|who|which|where|why|when|can|could|do|does|did|is|are|will|would|may|pay|warranty|guarantee)\b",
}
KEEP = re.compile(r"(?:\bnot|n't|\bnever|\bno)\b.*\b(?:cancel|late|forget|worry|sure|know)\b")
PLAN = re.compile(r"\b(?:i|we) (?:will|won't|shall|am going to|are going to)\b")  # neither a problem nor a landmark
OPEN = re.compile(r"\b(?:house|home|address|place|it|live|stay)(?: is|'s)?$|^(?:what|which|how)(?: \w+){0,2}$")  # more must follow
STRAY_TIME = re.compile(rf"(?:(?:and|to|between|from|at|the|hours?|o'clock|{'|'.join(rules.HOUR_WORDS)}|\d+)\b\W*)+")
EMPTY = re.compile(r"^(?:(?:it|that|this|there|is|was|be|i|we|you|will|the|a|an|at|on|in|of|to|from|pm|am"
                   r"|come|comes|came|coming|please|okay|ok|yes|time)\b\W*)+$")  # says nothing
LINK = re.compile(rf"^(?:(?:and|but|so|then|or|please|between|from|o'clock|with|where (?=the|there|my|it)|come (?=(?:{PLACE})\b))\b\s*)+"
                  r"|\s(?:and|but|so|or|between|from)$")

SURE = 0.75   # how close a reply must be to an example before we rely on it
ALARM = 0.7   # the same for a danger: better a false alarm than a missed danger


def join_house_number(reply: str) -> str:
    """ "House no. 12" and "plot number 1, 2, 3" are one piece, and "flat number two to four" is no time but a misheard 2 2 4."""
    number = rules.NUMBER
    reply = re.sub(rf"(?<=\w )no\. ?(?={number})", "number ", reply, flags=re.IGNORECASE)
    reply = re.sub(rf"\b({number}), ?(?={number})", r"\1 ", reply, flags=re.IGNORECASE)
    return re.sub(rf"\b(number {number}) to (?={number})", r"\1 two ", reply, flags=re.IGNORECASE)


def split(reply: str) -> list[str]:
    """ "it leaks and my house is near the park" -> ["it leaks", "my house is near the park"] """
    parts = []
    for part in CUT.split(reply):
        part = LINK.sub("", part.strip(" -'\""))
        if part and parts and OPEN.search(parts[-1]):
            parts[-1] += " " + part  # "my house is" + "near the park"
        elif re.search(r"[a-z]{2}", part) and not EMPTY.search(part):
            parts.append(part)
    return parts


@lru_cache
def examples() -> InMemoryVectorStore:
    store = InMemoryVectorStore(LocalEmbeddings())
    kinds = json.loads((config.ROOT / "data" / "examples.json").read_text())
    store.add_documents([Document(page_content=text, metadata={"kind": kind})
                         for kind, texts in kinds.items() for text in texts])
    return store


def nearest_example(part: str) -> tuple[str, float]:
    """The kind of the closest example, and how close it is from 0 to 1."""
    found = examples().similarity_search_with_score(part, k=len(examples().store))
    return next((example.metadata["kind"], similarity) for example, similarity in found
                if (kind := example.metadata["kind"]) not in MUST_SAY
                or re.search(MUST_SAY[kind], part) and not KEEP.search(part))


def kind_of(part: str, asked: str | None = None) -> str:
    """What a part of the reply is. `asked` is what the agent has just asked for."""
    if asked in ("problem", "landmark") and STRAY_TIME.fullmatch(part):
        return "unclear"  # the end of the reply before this one, such as "and four o'clock"
    kind, similarity = nearest_example(part)
    sure = similarity >= (ALARM if kind == "danger" else SURE)
    if ASKS.search(part) and not (sure and kind in ("unclear", "danger")):
        return "question"
    if NO_CALLS.search(part):
        return "do_not_call"
    if NOT_HOME.search(part):
        return "not_available"
    if REQUEST.search(part) and kind in ("problem", "landmark", "vague"):
        return "question"
    if sure:
        return kind
    if NEAR.search(part) and kind != "vague":  # "near noon" is a time
        return "landmark"
    if asked in ("problem", "landmark") and not PLAN.search(part):
        return asked  # not like any example, so it is most likely the answer to our question
    return "unclear" if kind in ("not_available", "do_not_call", "danger") else kind


@traceable(name="understand_by_example")
def by_example(reply: str, asked: str | None) -> CustomerReply:
    said = {}
    reply = rules.TIME_PHRASE.sub(", ", reply.lower())
    for part in split(AT_PLACE.sub(", near ", KNOW_WHAT.sub(r"\1", reply))):
        said.setdefault(kind_of(part, asked), []).append(part)

    def words(kind: str) -> str:
        return " and ".join(said.get(kind, [])) or "none"

    if "do_not_call" in said or "not_available" in said:
        intent = "do_not_call" if "do_not_call" in said else "not_available"
    elif "question" in said:
        intent = "ask_question"
    else:
        intent = "give_details" if said.keys() & {"problem", "danger", "landmark", "vague"} else "unclear"
    return CustomerReply(intent=intent, problem=words("danger" if "danger" in said else "problem"),
                         landmark=words("landmark"), slot="vague" if "vague" in said else "none",
                         danger="danger" in said, question_en=said.get("question", ["none"])[0])


def understand(reply: str, asked: str | None = None) -> CustomerReply:
    reply = join_house_number(reply)
    data = llm.extract(reply) if config.BRAIN == "llm" else by_example(reply, asked)
    exact = rules.exact_slot(reply)
    if exact:
        data.slot = exact
        data.intent = "give_details" if data.intent == "unclear" else data.intent
    elif data.slot in config.SLOTS and not rules.names_hour_in(reply, data.slot):
        data.slot = "vague"  # the language model named a time that the customer did not say
    data.danger = data.danger or rules.is_dangerous(reply)  # code may add a danger, but never removes one
    return data
