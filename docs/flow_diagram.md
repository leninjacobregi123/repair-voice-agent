# Flow diagram

The complete system with its containers and databases is in [architecture.png](architecture.png).

## The live call (`app/web`)

Everything inside the box runs in the app container, without internet.

```mermaid
flowchart LR
    Y([Customer]) <-->|voice and keys| P["Page in Chrome"]
    subgraph D["The device"]
        W["WebPhone<br/>dial, say, listen, hang_up"]
        W -->|"sound"| H["Ear: has the customer finished?<br/>Speech recognition (voice/hearing.py)"]
        H -->|"words"| T["Translation into English<br/>(voice/translation.py)"]
        T --> G["Agents<br/>LangGraph"]
        G -->|"key of a fixed sentence"| L["Language file<br/>(data/languages)"]
        L -->|"sentence in the customer's language"| V["Voice (voice/speech.py)"]
        V -->|"sound"| W
    end
    P <-->|"sound and messages<br/>over a WebSocket"| W
```

## The day (main graph, `app/agents/day_graph.py`)

```mermaid
flowchart TD
    S([Start]) --> N[next_customer]
    N -->|booked visit left, or free slot + waiting customer| C[["call_customer<br/>agents 1 and 2"]]
    N -->|nobody left| P[publish_schedule]
    C --> D["decision_agent<br/>agent 3: keep, hold or release"]
    D -->|human needed| H["human_handoff<br/>human queue"]
    D -->|no human needed| N
    H --> N
    P --> E([End])
```

## One phone call (subgraph, `app/agents/call_graph.py`)

```mermaid
flowchart TD
    S([Start]) --> A["calling_agent<br/>rings, then: press 1, 2 or 3"]
    A -->|wrong key or no answer, tries left| A
    A -->|confirm or reschedule| K["check_details<br/>reserve slot, choose next question"]
    A -->|spoke a sentence| U
    A -->|cancel, hung up, or tries used up| Z[close_call]
    K -->|something missing, slot full or vague| B["detail_agent<br/>asks one question"]
    K -->|complete, or still unclear| Z
    B -->|reply| U["understand<br/>danger words, then reply to JSON"]
    B -->|silence| K
    B -->|hung up| Z
    U -->|details| K
    U -->|question| Q["answer_question<br/>RAG over FAQ and prices"]
    U -->|urgent, not home, do not call, model error| Z
    U -->|no choice made yet| A
    Q -->|choice made| K
    Q -->|no choice made yet| A
    Z --> E([End])
```
