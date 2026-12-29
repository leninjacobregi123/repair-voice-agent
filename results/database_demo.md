# Database demo

Real output after `python -m app day`.

## PostgreSQL: the table schema

This is [db/schema.sql](../db/schema.sql).

```sql
CREATE TABLE IF NOT EXISTS customers (
    id          INT PRIMARY KEY,
    name        TEXT NOT NULL,
    phone       TEXT NOT NULL UNIQUE,
    language    TEXT NOT NULL CHECK (language IN ('en', 'hi')),
    do_not_call BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS technicians (
    id   INT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS visits (
    id          SERIAL PRIMARY KEY,
    customer_id INT  NOT NULL REFERENCES customers(id),
    visit_date  DATE NOT NULL,
    appliance   TEXT NOT NULL,
    problem     TEXT,
    landmark    TEXT,
    source      TEXT NOT NULL CHECK (source IN ('booked', 'waiting_list')),
    status      TEXT NOT NULL DEFAULT 'booked'
        CHECK (status IN ('booked', 'confirmed', 'rescheduled', 'cancelled', 'human_review')),
    UNIQUE (customer_id, visit_date)
);

CREATE TABLE IF NOT EXISTS waiting_list (
    id          INT PRIMARY KEY,           -- also the queue order
    customer_id INT  NOT NULL REFERENCES customers(id),
    appliance   TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'waiting'
        CHECK (status IN ('waiting', 'offered', 'scheduled', 'not_scheduled'))
);

-- Every key press, silence and spoken reply to the menu.
CREATE TABLE IF NOT EXISTS call_responses (
    id         SERIAL PRIMARY KEY,
    run_id     TEXT NOT NULL,
    visit_id   INT  NOT NULL REFERENCES visits(id),
    raw_input  TEXT,                       -- NULL means nobody answered
    result     TEXT NOT NULL
        CHECK (result IN ('confirm', 'cancel', 'reschedule', 'wrong_key', 'no_answer', 'hung_up', 'spoke')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 'held' = reserved but not safe to dispatch yet. 'confirmed' = technician goes.
CREATE TABLE IF NOT EXISTS schedule (
    visit_id      INT  PRIMARY KEY REFERENCES visits(id),        -- one slot per visit
    technician_id INT  NOT NULL REFERENCES technicians(id),
    visit_date    DATE NOT NULL,
    slot          TEXT NOT NULL CHECK (slot IN ('09-11', '11-13', '14-16', '16-18')),
    status        TEXT NOT NULL DEFAULT 'held' CHECK (status IN ('held', 'confirmed')),
    reason        TEXT,
    UNIQUE (technician_id, visit_date, slot)                     -- no double booking
);
```

## PostgreSQL: tomorrow's schedule by technician

```sql
-- Tomorrow's schedule by technician
SELECT t.name AS technician, s.slot, c.name AS customer, v.appliance,
       v.problem, v.landmark, s.status, s.reason
FROM schedule s
JOIN technicians t ON t.id = s.technician_id
JOIN visits v      ON v.id = s.visit_id
JOIN customers c   ON c.id = v.customer_id
WHERE s.visit_date = CURRENT_DATE + 1
ORDER BY t.name, s.slot;
```

```text
 technician | slot  |   customer   |    appliance    |                 problem                  |          landmark          |  status   |                                                      reason
------------+-------+--------------+-----------------+------------------------------------------+----------------------------+-----------+-------------------------------------------------------------------------------------------------------------------
 Amit       | 09-11 | Asha Rao     | washing machine | washing machine not spinning             | near City Mall             | confirmed | Customer confirmed 9 to 11 am
 Amit       | 11-13 | Ravi Kumar   | air conditioner |                                          |                            | held      | Needs a human: no answer after 2 tries; 11 am to 1 pm held, technician not sent
 Amit       | 14-16 | Arjun Das    | air conditioner | AC remote not working                    | behind Apollo hospital     | confirmed | Customer confirmed 2 to 4 pm
 Amit       | 16-18 | Meena Iyer   | washing machine | water leaking from machine               | Ram mandir ke paas         | confirmed | Customer confirmed 4 to 6 pm
 Bala       | 09-11 | Pooja Nair   | fridge          | fridge making loud noise                 | opposite the post office   | confirmed | Customer confirmed 9 to 11 am
 Bala       | 11-13 | Sunita Devi  | water purifier  | water filter is broken                   | opposite government school | confirmed | Customer confirmed 11 am to 1 pm
 Bala       | 14-16 | Deepak Joshi | air conditioner | AC not cooling                           | near SBI bank              | confirmed | Customer confirmed 2 to 4 pm
 Bala       | 16-18 | Karan Mehta  | microwave       |                                          |                            | held      | Needs a human: customer opted out: "Do not call me again"; 4 to 6 pm held, technician not sent
 Chitra     | 09-11 | Imran Ali    | washing machine | machine not working                      | near stand                 | confirmed | Customer confirmed 9 to 11 am
 Chitra     | 11-13 | John Mathew  | fridge          | There is a burning smell from the fridge |                            | held      | Urgent: safety risk reported: "There is a burning smell from the fridge"; 11 am to 1 pm held, technician not sent
 Chitra     | 14-16 | Vikram Singh | fridge          | fridge not cooling                       | shiv mandir                | confirmed | Customer chose 2 to 4 pm
(11 rows)
```

## PostgreSQL: a double booking is refused

```text
UPDATE schedule SET technician_id = 1, slot = '09-11' WHERE visit_id = 2;
ERROR:  duplicate key value violates unique constraint "schedule_technician_id_visit_date_slot_key"
DETAIL:  Key (technician_id, visit_date, slot)=(1, 2026-12-30, 09-11) already exists.
```

## MongoDB: one saved call

```js
{
  _id: ObjectId('6b335c4f0ad981e376b88d51'),
  run_id: 'full-day-2d6511',
  visit_id: 2,
  customer: 'Vikram Singh',
  outcome: 'rescheduled',
  transcript: [
    {
      who: 'agent',
      text: 'नमस्ते Vikram Singh, मैं रिपेयर सर्विस की ऑटोमैटिक असिस्टेंट बोल रही हूं। fridge की रिपेयर विज़िट कल 09-11 बजे है। पक्का करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएं। या बस बोलिए: पक्का करो, कैंसिल करो, या समय बदलो।'
    },
    {
      who: 'customer',
      text: '3'
    },
    {
      who: 'agent',
      text: 'ठीक है, समय बदल देते हैं। इनमें से कौन सा समय ठीक रहेगा: 14-16 या 16-18?'
    },
    {
      who: 'customer',
      text: 'फ्रिज ठंडा नहीं कर रहा है, शिव मंदिर के पास, दोपहर 2 से 4 बजे'
    },
    {
      who: 'agent',
      text: 'हो गया, आपकी विज़िट अब कल 14-16 बजे है। धन्यवाद!'
    }
  ],
  extracted: [
    {
      reply: 'फ्रिज ठंडा नहीं कर रहा है, शिव मंदिर के पास, दोपहर 2 से 4 बजे',
      json: {
        intent: 'give_details',
        problem: 'fridge not cooling',
        landmark: 'shiv mandir',
        slot: '14-16',
        danger: false,
        question_en: 'none'
      }
    }
  ],
  created_at: ISODate('2026-12-29T07:07:59.323Z')
}
```

## MongoDB: cases sent to a human

```js
// Cases the latest run sent to a human, urgent ones first. Usage: mongosh <url>/repair db/human_cases.js
const latest = db.human_queue.find().sort({ created_at: -1 }).limit(1).next();
db.human_queue.find(
  { status: "open", run_id: latest.run_id },
  { _id: 0, visit_id: 1, customer: 1, priority: 1, reason: 1 }
).sort({ priority: 1, visit_id: 1 }).forEach(d => printjson(d));
```

```js
{
  visit_id: 6,
  customer: 'John Mathew',
  priority: '1-urgent',
  reason: 'Urgent: safety risk reported: "There is a burning smell from the fridge"; 11 am to 1 pm held, technician not sent'
}
{
  visit_id: 4,
  customer: 'Ravi Kumar',
  priority: '2-normal',
  reason: 'Needs a human: no answer after 2 tries; 11 am to 1 pm held, technician not sent'
}
{
  visit_id: 7,
  customer: 'Fatima Khan',
  priority: '2-normal',
  reason: 'Freed 2 to 4 pm, a human must agree a new date: customer said "Actually, I will not be home"'
}
{
  visit_id: 10,
  customer: 'Karan Mehta',
  priority: '2-normal',
  reason: 'Needs a human: customer opted out: "Do not call me again"; 4 to 6 pm held, technician not sent'
}
{
  visit_id: 13,
  customer: 'Lakshmi Menon',
  priority: '2-normal',
  reason: 'Needs a human: no answer after 2 tries; slot offered to the next person'
}
```
