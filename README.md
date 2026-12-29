# Repair Visit Voice Agent

Calls customers of a home appliance repair service, confirms tomorrow's visit, collects the details in the customer's
own language, and builds the technician schedule.

It is a **live voice call** in the browser: the phone rings, you answer, the agent talks, and you reply by speaking or
pressing keys. Speech recognition, translation and voices run **on the device itself**: no graphics card, no cloud and,
after the set-up, no internet. All customer data is made up.

![A call in Bengali](docs/call.png)

**Languages:** Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Nepali, Odia, Punjabi, Tamil, Telugu,
Urdu and English.

| Agent | Job | Code |
|---|---|---|
| 1. Calling | "Press 1 to confirm, 2 to cancel, 3 to reschedule", saves every response | `app/call_graph.py` |
| 2. Detail | Gets problem, landmark and time slot, turns free speech into JSON | `app/call_graph.py`, `app/understanding.py` |
| 3. Decision | Keeps, holds or frees each slot with a one-line reason, fills freed slots | `app/decision.py`, `app/main_graph.py` |

| Other parts | Job | Code |
|---|---|---|
| FAQ answers (RAG) | Finds the section of the FAQ that answers the question. If none does, a human does | `app/rag.py`, `data/faq.md` |
| Speech recognition | Notices when you have finished, then writes down what you said | `app/hearing.py` |
| Translation | Into English, so that the agents only have to understand one language | `app/translation.py` |
| Voice | Text to speech | `app/speech.py` |
| Languages | One file per language: what the agent says, menu words, danger words | `data/languages`, `app/languages.py` |
| Page | Rings, plays the agent, sends your voice, shows what each agent did | `app/page`, `app/web.py` |

The agents are two LangGraph graphs: one for a single call (`app/call_graph.py`) and one for the whole day
(`app/main_graph.py`), which uses the first one for every customer.

**Main idea:** AI models only turn speech into data. Plain Python makes every decision, so the same facts always give
the same result and each rule can be tested.

## Setup

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), Docker and Google Chrome. No paid API key is needed.

```bash
uv sync
cp .env.example .env
docker compose up -d --wait            # PostgreSQL on port 5440, MongoDB on port 27018
uv run python -m app download en hi    # the AI models for English and Hindi. Without names: all 14 languages, 3 GB
```

One Indian language needs about 550 MB. Each further one adds about 210 MB.

## Talk to the agent

```bash
uv run python -m app live
```

Open http://127.0.0.1:8000 and click **Ring my phone**. Chrome asks for the microphone the first time.

- **One call:** pick a customer in the schedule and a language. **Test cases:** the 8 cases, with what to say in each
  language, and whether the case passed. **Whole day:** all 10 customers, then the waiting list.
- Say what the agent offers, such as **"cancel it"**, or press 1, 2 or 3.
- Laptop speakers are fine: the agent listens only after it has finished. Keep the room quiet, because other voices are
  taken for yours.
- The 12 keys are the dots of a *kolam*, a South Indian floor drawing. The voices draw one line around them, white for
  the agent and yellow for you. If the visit is settled, the line closes and flies into the schedule.

## Run without a voice

The same agents, with typed or scripted customers:

```bash
uv run python -m app call 1       # you type as customer 1
uv run python -m app case 6 ta    # one test case, here in Tamil
uv run python -m app cases        # all 8, writes results/test_cases.md
uv run python -m app languages    # a computer voice speaks all 8 in every language, writes results/languages.md
uv run python -m app day          # 10 calls, then the waiting list
uv run python -m app schedule     # tomorrow's schedule
uv run python -m app seed         # reset the mock data

uv run pytest                     # unit tests: the databases must run
uv run pytest tests/live_llm.py   # the language model, only for BRAIN=llm
```

## Submission files

| Asked for | Where |
|---|---|
| Flow diagram | [docs/flow_diagram.md](docs/flow_diagram.md) |
| Integration design | [docs/integration_design.pdf](docs/integration_design.pdf) ([source](docs/integration_design.md)) |
| Results for the 8 cases | [results/test_cases.md](results/test_cases.md) |
| The 8 cases as live voice calls | [results/voice_cases.md](results/voice_cases.md) |
| The 8 cases, spoken in every language | [results/languages.md](results/languages.md) |
| Full-day run | [results/full_day.txt](results/full_day.txt) |
| Database demo (schema, queries, document) | [results/database_demo.md](results/database_demo.md) |
| 10 fine-tuning samples | [data/finetune_samples.jsonl](data/finetune_samples.jsonl) |
| FAQ and price list | [data/faq.md](data/faq.md) |
| LangSmith traces | Successful: _add link_. Failed: _add link_ |
| Demo video | _add link_ |

## Two brains

Both turn a reply into the same JSON (`CustomerReply` in `app/models.py`). Everything after that is identical.

| | `BRAIN=small` (default) | `BRAIN=llm` |
|---|---|---|
| How | Cuts the reply into parts and compares each part with example sentences (`data/examples.json`) | Asks a language model with a prompt and structured output (LangChain, `app/llm.py`) |
| Model | 67 MB, on the processor | `qwen3:4b` in [Ollama](https://ollama.com), 2.5 GB, better with a graphics card |
| Time for one reply | about 0.01 s | about 1.7 s with a GTX 1650 |
| Typed Hindi in Latin letters ("AC thanda nahi kar raha") | Only times and danger words | Yes |

To use the language model: `ollama pull qwen3:4b`, then `BRAIN=llm uv run python -m app cases`.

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
| Burning smell, smoke, sparks, shock, escaping gas | Safety advice, urgent human case, no more questions |
| Question not in the FAQ | Say so. The visit continues and a human calls back |
| "Do not call me again" | Saved at once and checked before every call. A human decides about the visit |
| An AI model fails | A human takes the case |

"Held" means the slot stays reserved but no technician is sent. Waiting-list customers are called before they
get a slot. If they do not accept, it goes to the next person.

## On a small device

Everything runs on the processor, with 8 bit models and ONNX Runtime. Set `THREADS` in `.env` to the number of cores that
the models may use.

The app with all its models was tried on **one core of a laptop** (2 threads of a Ryzen 5 5600H) with 1 GB of memory and no graphics
card. All 6 calls passed, in Hindi, Tamil and English. Then Chrome with the page had to share that core: 2 of 2 Hindi calls passed.

| What | Measured |
|---|---|
| Memory of the app with its models | 0.5 GB at the start, up to 0.9 GB in a call |
| Memory of both databases | 0.2 GB |
| Memory of Chrome with the page | 0.4 GB |
| From your last word to the agent's answer | 1.9 to 4 seconds after an open question, including the 1.2 seconds of quiet that end your turn |
| The page | 60 pictures a second, even while the models work |

The target is a board like the Raspberry Pi 5 with 4 GB. The app was run on an imitation of its processor (Cortex-A76, with
QEMU): all 8 spoken cases passed in Hindi. This shows that the voices, the AI models and the agents work there, but not how fast.
The page and the databases were not part of that test, and the app was **not tested on a real board yet**. Keep `mongo:7` there:
newer 8.x versions are reported to crash on it. Older boards such as the Pi 4 cannot run MongoDB 5 or newer. Chromium works like Chrome.

- **Offline:** after `download`, no part of the app needs the internet. LangSmith tracing does, so keep it switched off.
- **Microphone:** browsers allow it only on the device itself (`127.0.0.1`) or over HTTPS. So open the page on the device,
  for example on its touch screen. The page fits 800×480 pixels.
- **Fixed versions:** `data/model_versions.json` holds the exact version of every model.

## How the voice works

1. **Speaking:** Piper turns the agent's sentence into sound. The sentences are fixed text in `data/languages`, so the agent
   can never promise something wrong. The first sentence is prepared while the phone rings.
2. **Listening:** the page sends the microphone's sound to the app. A tiny model notices speech, and a short quiet
   ends your turn: 0.8 seconds at the menu, and 1.2 after an open question, because people stop to think.
3. **Understanding the sound:** a speech recogniser for each language (IndicConformer by AI4Bharat) writes down the words.
4. **Translating:** one model for all Indian languages (IndicTrans2 by AI4Bharat) translates them into English.
5. **The agents do not know it is a voice call.** They use four methods: `dial`, `say`, `listen`, `hang_up`
   (`app/phone.py`). The browser call, the typed call and the tests are three versions of that class.

## Safety nets around the AI models

- **Danger words are searched three times:** in the sound itself, in the customer's own words and in the English
  translation. So one mistake of a model cannot hide them.
- **Unclear is not guessed.** If "confirm" and "change" fit the sound almost equally well, or "yes" and "what?", the agent asks again.
- **Costly decisions need their own words.** "I am at home" can never end the visit, because the reply must contain a word such
  as "not" or "away" (`MUST_SAY` in `app/understanding.py`).
- **Exact times** such as "2 to 4" are read by code. If a language model names a time the customer did not say, it is
  treated as vague.
- **FAQ answers are read word for word.** The search only picks the section, and a price is only read out if it fits the
  appliance. When a language model wrote answers itself, it once turned Rs 2500 into Rs 250.

## Limits

- The call runs in Chrome, not over a phone line. A Twilio or Exotel version of `Phone` would add that.
- It was tested with computer-made voices, and in only three calls with a real one (English and Malayalam). Real voices, accents
  and noise will be understood less well.
- The texts in the 14 languages were written with AI and tested by the app. Native speakers should check them before real use.
- Maithili and Konkani were tried too, but left out: we found no suitable voice for them, and with borrowed voices the app missed
  one danger warning in five.
- Single short words are the hardest to hear. That is why the agent offers "cancel it" instead of "cancel", and the keys.
- The danger check prefers a false alarm to a missed danger. Still, it missed about 1 in 100 spoken warnings in our tests.
- You can interrupt the agent with a key, but not by talking over it.
- The agent repeats the time you choose, but not the problem or the landmark, so a mistake there is only noticed by a person.
  The original words are kept in MongoDB, next to the translation.
- Rescheduling covers tomorrow only. Other dates go to a human.
- Calls run one after another. The live page lists cases for a human but cannot close them.

## Models and licences

| Model | Used for | Licence |
|---|---|---|
| [IndicConformer](https://huggingface.co/OpenVoiceOS-Model-Exports) by AI4Bharat, ONNX export by OpenVoiceOS | Speech recognition, 12 languages | MIT |
| [IndicConformer for Assamese](https://huggingface.co/parismitaglobalsolutions/indicconformer-sherpa-onnx) | Speech recognition | Apache 2.0 |
| [Parakeet 110M](https://huggingface.co/OpenVoiceOS-Model-Exports/nvidia-parakeet-tdt_ctc-110m-onnx) by NVIDIA | Speech recognition, English | CC BY 4.0 |
| [IndicTrans2 200M](https://huggingface.co/Gowtham-Docglasses-AI/indictrans2-indic-en-dist-200M-ONNX-int8) by AI4Bharat | Translation into English | MIT |
| [Piper voices](https://huggingface.co/rhasspy/piper-voices) | The agent's voices | Free licences, mostly CC BY-SA 4.0. **The Hindi voice, which also speaks Punjabi, is for non-commercial use only** |
| [Silero VAD](https://huggingface.co/onnx-community/silero-vad) | Notices speech | MIT |
| [bge-small-en-v1.5](https://huggingface.co/BAAI/bge-small-en-v1.5) | Search in the FAQ and the examples | MIT |
| [Anek](https://github.com/EkType/Anek), [Noto Nastaliq Urdu](https://github.com/notofonts/nastaliq) | Letters on the page | OFL 1.1 |
