# Repair Visit Voice Agent

Calls customers of a home appliance repair service, confirms tomorrow's visit, collects details in Hindi
or English, and builds the technician schedule.

It is a **live voice call** in the browser: the phone rings, you answer, the agent talks, and you reply by
speaking or pressing keys. All customer data is made up.

| Agent | Job | Code |
|---|---|---|
| 1. Calling | "Press 1 to confirm, 2 to cancel, 3 to reschedule", saves every response | `app/call_graph.py` |
| 2. Detail | Gets problem, landmark and time slot, turns free text into JSON | `app/call_graph.py`, `app/llm.py`, `app/prompts.py` |
| 3. Decision | Keeps, holds or frees each slot with a one-line reason, fills freed slots | `app/decision.py`, `app/main_graph.py` |

| Other parts | Job | Code |
|---|---|---|
| FAQ answers (RAG) | Finds the closest sections of the FAQ and price list. If none answers the question, a human does | `app/rag.py` |
| Phone screen | Rings, plays the agent, listens to you, shows what each agent did | `app/page.html` |
| Server | Connects the page to the agents | `app/web.py` |
| Agent's voice | Text to speech with Piper | `app/speech.py` |

**Main idea:** the LLM only turns speech into data. Plain Python makes every decision, so the same facts
always give the same result and each rule can be tested.

## Setup

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker, [Ollama](https://ollama.com) and Google Chrome.
No paid API key is needed.

```bash
uv sync
cp .env.example .env
docker compose up -d --wait      # PostgreSQL on port 5440, MongoDB on port 27018
ollama pull qwen3:4b
```

## Talk to the agent

```bash
uv run python -m app live
```

Open http://127.0.0.1:8000 in **Google Chrome** and click **Call me**. The button is faded while the models load.

- **First time only:** Chrome asks for the microphone and downloads its speech recognition (about 320 MB on disk). The
  app downloads two voices and a small search model (about 190 MB).
- **One call:** play any customer, in English or Hindi. **Test case:** the 8 cases, with what to say.
  **Whole day:** all 10 customers, then the waiting list.
- Say **confirm**, **cancel** or **change**, or press 1, 2 or 3. Chrome often misses a single spoken "one".
- Laptop speakers are fine: the page listens only after the agent has finished. Keep the room quiet, because other
  voices are taken for yours.

## Run without a voice

The same agents, with typed or scripted customers. `test_cases.md` and `full_day.txt` in `results/` were made this way.

```bash
uv run python -m app call 1      # you type as customer 1
uv run python -m app case 6      # one test case
uv run python -m app cases       # all 8, writes results/test_cases.md
uv run python -m app day         # 10 calls, then the waiting list
uv run python -m app schedule    # tomorrow's schedule
uv run python -m app seed        # reset the mock data

uv run pytest                    # unit tests: databases needed, no LLM
uv run pytest tests/live_llm.py  # real model on Hindi, Hinglish and English replies
```

## Submission files

| Asked for | Where |
|---|---|
| Flow diagram | [docs/flow_diagram.md](docs/flow_diagram.md) |
| Integration design | [docs/integration_design.pdf](docs/integration_design.pdf) ([source](docs/integration_design.md)) |
| Results for the 8 cases | [results/test_cases.md](results/test_cases.md) |
| The 8 cases as live voice calls | [results/voice_cases.md](results/voice_cases.md) |
| Full-day run | [results/full_day.txt](results/full_day.txt) |
| Database demo (schema, queries, document) | [results/database_demo.md](results/database_demo.md) |
| 10 fine-tuning samples | [data/finetune_samples.jsonl](data/finetune_samples.jsonl) |
| FAQ and price list | [data/faq.md](data/faq.md) |
| LangSmith traces | Successful: _add link_. Failed: _add link_ |
| Demo video | _add link_ |

## Which data goes in which database

**PostgreSQL** holds customers, visits, technicians, waiting list, call responses and the schedule. These
have a fixed shape, refer to each other and must never contradict each other. Constraints and transactions
enforce that.

**MongoDB** holds call transcripts, extracted JSON, decision logs and the human queue. Every call has a
different number of turns and the JSON will change as the agent improves. Each call is written once and read
back as one document, so no joins are needed.

**No double booking:** `UNIQUE (technician_id, visit_date, slot)` in `db/schema.sql`. If two callers want
the same place, PostgreSQL accepts one and the other is offered different times. `tests/test_data.py` proves
it with 8 simultaneous requests for one place.

## Rules we chose

| Situation | What happens |
|---|---|
| Customer confirms | The booked time stays. The agent says "If another time suits you better, just tell me" and moves the visit if they name one |
| Wrong key, or words we cannot make out | Ask again, up to 3 times, then a human. Slot held |
| No answer | Call twice, then a human. Slot held, technician not sent |
| Customer hangs up early | A human. Slot held |
| Not home, or wants another day | Slot freed for the waiting list. A human arranges a new date |
| Vague time | Offer exact free slots once. If still vague, a human |
| Slot full | Offer only slots that are really free |
| Burning smell, smoke, sparks, shock | Safety advice, urgent human case, no more questions |
| Question not in the FAQ | Say so. The visit continues and a human calls back |
| "Do not call me again" | Saved at once and checked before every call. A human decides about the visit |
| Language model fails | A human takes the case |

"Held" means the slot stays reserved but no technician is sent. Waiting-list customers are called before they
get a slot. If they do not accept, it goes to the next person.

## How the voice works

1. **Speaking:** Piper turns each sentence into sound on this computer, in under half a second.
2. **Listening:** Chrome turns your speech into text on this computer. If that cannot be set up, the page asks
   before using Google's online version.
3. **Whose turn:** the page listens only after the agent has finished. One second after your last words, your
   turn ends. Measured: a 0.8 second pause inside a sentence does not cut you off.
4. **The agents do not know it is a voice call.** They use four methods: `dial`, `say`, `listen`, `hang_up`
   (`app/phone.py`). The browser call, the typed call and the tests are three versions of that class.

## Safety nets around the LLM

- **Danger words** in English, Hindi and Hinglish are checked in code before the model runs. The model is a second
  check, for dangers that are not on the list, such as a melted wire.
- **A hurry is not a danger.** The model's field is called `danger`. When it was called `urgent`, the model took
  "please come quickly" for an emergency.
- **Exact times** such as "2 to 4" are read by code. If the model names a time the customer did not say, it is
  treated as vague.
- **Mishearing** is expected: "426" is read as "4 to 6", and "जलने के बदबु" still counts as a burning smell.
- **FAQ answers are read word for word.** The model only picks the section. When it wrote answers itself,
  it once turned Rs 2500 into Rs 250.

## Limits

- The call runs in Chrome, not over a phone line. A Twilio or Exotel version of `Phone` would add that.
- It was tested with computer-made voices in English and Hindi. Real voices and noise may be recognised less well.
- The agent answers 3 to 6 seconds after you stop talking (laptop with a GTX 1650). About 2 seconds are needed to be
  sure you have finished. Most of the rest is the local language model.
- The danger check prefers a false alarm to a missed danger. "Near the fire station" is still taken for a fire.
- You can interrupt the agent with a key, but not by talking over it.
- The agent does not read your details back, so a misheard landmark is only noticed by a person.
- `qwen3:4b` is a small model and can shorten a landmark, so the original words are kept in MongoDB.
- Rescheduling covers tomorrow only. Other dates go to a human.
- Calls run one after another. The live page lists cases for a human but cannot close them.

## LangSmith

Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY` in `.env`. Then:

```bash
uv run python -m app case 5          # successful trace
uv run python -m app failed-trace    # failed trace: uses a model name that does not exist
```

The failure is caused on purpose. In normal use the same error becomes a human handoff.
