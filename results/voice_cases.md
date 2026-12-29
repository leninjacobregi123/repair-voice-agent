# The 8 test cases as live voice calls

Played on 29 December 2026 through the real page in Google Chrome, with `python -m app live` running. The customers were
computer-made voices with an Indian accent, not real people. The agent's own voice was also fed into the microphone,
as a loudspeaker would do.

**8 of 8 passed.** After the customer stopped talking, the agent answered in 3 to 5 seconds (usually about 4).

| Case | Customer behaviour | Pressed or said | What Chrome heard | Outcome | Slot | Human | Result |
|---|---|---|---|---|---|---|---|
| 1 | Presses 7 | Pressed 7<br>Pressed 7<br>Pressed 7 | keys only | wrong_key | hold | yes | pass |
| 2 | Does not answer | Declined the call<br>Declined the call | nothing | no_answer | hold | yes | pass |
| 3 | Presses 1, then says "Actually, I will not be home" | Pressed 1<br>"Actually, I will not be home." | Actually I will not be home | not_home | release | yes | pass |
| 4 | Says "Come sometime after lunch, maybe" | Pressed 3<br>"Come sometime after lunch, maybe."<br>"Any time in the afternoon, I am not sure." | Come sometime after lunch maybe<br>Anytime in the afternoon I'm not sure | unclear | hold | yes | pass |
| 5 | Asks for a slot that is already full | Pressed 3<br>"The TV has no picture, near Metro station, come eleven to one."<br>"Okay, four to six." | The TV has no picture near Mitchell station from 11:00 to 1<br>Okay four to six | rescheduled | keep | no | pass |
| 6 | Reports a burning smell from the appliance | Pressed 1<br>"There is a burning smell from the fridge." | There's a burning smell from the fridge | urgent | hold | yes | pass |
| 7 | Asks "How much will the repair cost?" | Pressed 1<br>"How much will the repair cost?"<br>"The AC is not cooling."<br>"Near SBI bank." | How much will the repair cost<br>The AC is not cooling<br>Nearest bi bank | confirmed | keep | yes | pass |
| 8 | Says "Do not call me again" | Pressed 1<br>"Do not call me again." | Do not call me again | do_not_call | hold | yes | pass |

Case 2 was also played without touching the phone at all: it rang out twice, 25 seconds each, with the same result.

The decisions match [test_cases.md](test_cases.md), where the customers reply with text.
