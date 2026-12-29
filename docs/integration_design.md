# Integration design: plugging into an existing booking platform

The booking platform stays the owner of bookings. Our service makes the calls and sends back decisions.

```mermaid
flowchart TB
    subgraph BP[Booking platform]
        API[Booking API]
        DISP[Staff dashboard]
    end
    subgraph VS[Voice agent service]
        GW[API and webhook receiver] --> Q[(Job queue)]
        Q --> W[LangGraph workers]
        W --> PG[(PostgreSQL)]
        W --> MG[(MongoDB)]
        PG --> OUT[Outbox sender]
        Q -.->|3 retries failed| DLQ[(Dead letter queue)]
        OUT -.->|3 retries failed| DLQ
    end
    TEL[Twilio or Exotel]
    API -->|"(1) booking webhooks"| GW
    W -->|"(2) start call, speak"| TEL
    TEL -->|"(3) key, speech, call status"| GW
    OUT -->|"(4) visit decision"| API
    OUT -->|"(5) human case"| DISP
    DLQ --> DISP
```

| API | Direction | Purpose |
|---|---|---|
| `GET /visits?date=` | we call platform | Load tomorrow's visits at 5 pm |
| `GET /waiting-list` | we call platform | Load the waiting customers, in order |
| `PATCH /visits/{id}` | we call platform | Send confirmed, moved or cancelled, with the reason |
| `POST /visits` | we call platform | Book a waiting customer who accepted a freed slot |
| `POST /handoffs` | we call platform | Open a case for staff |
| `POST /calls` | platform calls us | Call one customer now |

| Webhook | From | What we do |
|---|---|---|
| `booking.created`, `booking.updated`, `booking.cancelled` | platform | Update our copy; stop any pending call if cancelled |
| `call.input` (key or speech) | telephony | Resume that call's graph |
| `call.status` (no answer, busy, failed) | telephony | Save the response, then retry or hand off |
| `handoff.resolved` | platform | Release or confirm the held slot |

**Tables.** PostgreSQL: the six tables in `db/schema.sql`, LangGraph's checkpoint tables, and three for integration: `external_refs`
(our id to platform id), `webhook_events` (`event_id` unique) and `outbox` (messages still to send).
MongoDB: `calls`, `decisions`, `human_queue`.

| Failure | Handling |
|---|---|
| Same webhook arrives twice | `event_id` is unique, so the second one is ignored |
| Fake webhook | Check the HMAC signature and timestamp; reject if wrong |
| Platform API is down | Schedule change and outbox row are saved in one PostgreSQL transaction; 3 retries, after 1, 5 and 15 minutes, then dead letter queue and staff alert |
| Our PATCH is sent twice | Every request carries an `Idempotency-Key` |
| Booking changed during the call | PATCH sends the version we read; on `409` we reload and pass it to a human |
| Two calls want one slot | `UNIQUE (technician_id, visit_date, slot)`; the loser is offered other times |
| Call drops halfway | Graph state is checkpointed; call back once, then human |
| Speech or language model fails | Keys still work and danger words are still checked; the case goes to a human |
| Customer opted out | `do_not_call` is checked before every dial; the platform gets it with the handoff |

**Privacy.** Phone numbers are masked in logs and traces, and transcripts are deleted after 90 days.
*This page is a design only. The repository implements the agents and databases, not these APIs.*
