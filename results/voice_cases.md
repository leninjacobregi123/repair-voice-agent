# The 8 test cases as live voice calls

Played on 29 December 2026 through the real page in Google Chrome, with `python -m app live` running. The customers were computer-made
voices, not real people. Their voice went into the browser's microphone, and everything ran on the processor of a laptop
(`THREADS=4`, no graphics card).

| Language | Passed | Time from the customer's last word to the agent's answer |
|---|---|---|
| English | 8 of 8 | 1.6 to 2.3 s, usually 1.8 s |
| Hindi | 8 of 8 | 2.0 to 3.9 s, usually 2.4 s |
| Tamil | 8 of 8 | 1.7 to 3.0 s, usually 2.1 s |

That time includes the pause that ends the customer's turn: 0.8 seconds at the menu, 1.2 after an open question.

## The same on a much smaller computer

The app ran on one processor core (2 threads) with 1 GB of memory, no swap and no graphics card.

| Language | Cases | Passed | Time to the answer |
|---|---|---|---|
| Hindi | 5, 6 | 2 of 2 | 2.4 to 4.0 s |
| English | 5, 7 | 2 of 2 | 1.9 to 2.8 s |
| Tamil | 5, 6 | 2 of 2 | 2.5 to 3.6 s |

## English

| Case | Customer behaviour | Pressed or said | What the app heard | Decision | Result |
|---|---|---|---|---|---|
| 1 | Presses 7 | Pressed 7<br>Pressed 7<br>Pressed 7 | keys only | Slot held, nobody is sent yet. Needs a human: no valid choice in 3 tries; 9 to 11 am held, technician not sent | pass |
| 2 | Does not answer | Declined the call<br>Declined the call | keys only | Slot held, nobody is sent yet. Needs a human: no answer after 2 tries; 9 to 11 am held, technician not sent | pass |
| 3 | Presses 1, then says "Actually, I will not be home" | Pressed 1<br>"Actually, I will not be home" | Actually, I will not be home. | Slot freed. Freed 9 to 11 am, a human must agree a new date: customer said "Actually, I will not be home." | pass |
| 4 | Says "Come sometime after lunch, maybe" | Pressed 3<br>"Come sometime after lunch, maybe"<br>"Any time in the afternoon, I am not sure" | Come sometime after lunch, maybe.<br>Any time in the afternoon, I am not sure. | Slot held, nobody is sent yet. Needs a human: time still vague after offering exact slots; 11 am to 1 pm held, technician not sent | pass |
| 5 | Asks for a slot that is already full | Pressed 3<br>"TV has no picture, near Metro station, come 11 to 1"<br>"Okay, 4 to 6 pm" | TV has no picture, near Metro Station, come eleven to one.<br>Okay, four to six PM. | The visit goes ahead. Customer chose 4 to 6 pm | pass |
| 6 | Reports a burning smell from the appliance | Pressed 1<br>"There is a burning smell from the fridge" | There is a burning smell from the fridge. | Slot held, nobody is sent yet. Urgent: safety risk reported: "There is a burning smell from the fridge."; 11 am to 1 pm held, technician not sent | pass |
| 7 | Asks "How much will the repair cost?" | Pressed 1<br>"How much will the repair cost?"<br>"AC is not cooling, near SBI bank" | How much will the repair cost?<br>The sea is not cooling, near Esbi bank.The AC is not cooling, near SBI bank. | The visit goes ahead. Customer confirmed 2 to 4 pm; a human must answer: "how much will the repair cost" | pass |
| 8 | Says "Do not call me again" | Pressed 1<br>"Do not call me again" | Do not call me again. | Slot held, nobody is sent yet. Needs a human: customer opted out: "Do not call me again."; 4 to 6 pm held, technician not sent | pass |

## Hindi

| Case | Customer behaviour | Pressed or said | What the app heard | Translation | Decision | Result |
|---|---|---|---|---|---|---|
| 1 | Presses 7 | Pressed 7<br>Pressed 7<br>Pressed 7 | keys only |  | Slot held, nobody is sent yet. Needs a human: no valid choice in 3 tries; 9 to 11 am held, technician not sent | pass |
| 2 | Does not answer | Declined the call<br>Declined the call | keys only |  | Slot held, nobody is sent yet. Needs a human: no answer after 2 tries; 9 to 11 am held, technician not sent | pass |
| 3 | Presses 1, then says "Actually, I will not be home" | Pressed 1<br>"दरअसल कल मैं घर पर नहीं हूँ" | दरअसल कल मैं घर पर नहीं हूँ | Actually, I'm not at home tomorrow. | Slot freed. Freed 9 to 11 am, a human must agree a new date: customer said "Actually, I'm not at home tomorrow." | pass |
| 4 | Says "Come sometime after lunch, maybe" | Pressed 3<br>"शायद दोपहर के खाने के बाद कभी आ जाइए"<br>"दोपहर में कभी भी, मुझे पक्का नहीं पता" | शायद दोपहर के खाने के बाद कभी आ जाइय<br>दोपहर में कभी भी मुझे पक्का नहीं पता | Maybe I'll come by sometime after lunch.<br>I never know for sure in the afternoon. | Slot held, nobody is sent yet. Needs a human: time still vague after offering exact slots; 11 am to 1 pm held, technician not sent | pass |
| 5 | Asks for a slot that is already full | Pressed 3<br>"टीवी में तस्वीर नहीं आ रही है, मेट्रो स्टेशन के पास, ग्यारह से एक बजे आइए"<br>"ठीक है, चार से छह बजे" | टीबी में तस्वीर नहीं आ रही है मेट्रो स्टेशन के पास ग्यारह से एक बजे आईये<br>ठीक है चार से छह बजे | TV is not showing the picture, come near the metro station at eleven to one o'clock.<br>Okay four to six o'clock. | The visit goes ahead. Customer chose 4 to 6 pm | pass |
| 6 | Reports a burning smell from the appliance | Pressed 1<br>"फ्रिज से जलने की बदबू आ रही है" | फ़्रिज से जलने की बदबू आ रही है | The fridge smells like it's burning. | Slot held, nobody is sent yet. Urgent: safety risk reported: "The fridge smells like it's burning."; 11 am to 1 pm held, technician not sent | pass |
| 7 | Asks "How much will the repair cost?" | Pressed 1<br>"रिपेयर में कितना खर्च आएगा?"<br>"एसी ठंडा नहीं कर रहा है, एसबीआई बैंक के पास" | रिपेयर में कितना खर्च आएगा<br>ऐसी ठंडा नहीं कर रहा है एसबीआई बैंड के पास | How much will the repair cost?<br>AC not cooling near SBI band | The visit goes ahead. Customer confirmed 2 to 4 pm; a human must answer: "how much will the repair cost" | pass |
| 8 | Says "Do not call me again" | Pressed 1<br>"मुझे दोबारा फ़ोन मत कीजिए" | मुझे दोबारा फ़ोन मत कीजिए | Don't call me again. | Slot held, nobody is sent yet. Needs a human: customer opted out: "Don't call me again."; 4 to 6 pm held, technician not sent | pass |

## Tamil

| Case | Customer behaviour | Pressed or said | What the app heard | Translation | Decision | Result |
|---|---|---|---|---|---|---|
| 1 | Presses 7 | Pressed 7<br>Pressed 7<br>Pressed 7 | keys only |  | Slot held, nobody is sent yet. Needs a human: no valid choice in 3 tries; 9 to 11 am held, technician not sent | pass |
| 2 | Does not answer | Declined the call<br>Declined the call | keys only |  | Slot held, nobody is sent yet. Needs a human: no answer after 2 tries; 9 to 11 am held, technician not sent | pass |
| 3 | Presses 1, then says "Actually, I will not be home" | Pressed 1<br>"நாளைக்கு நான் வீட்டில் இருக்க மாட்டேன்" | நாளைக்கு நான் வீட்டில் இருக்க மாட்டேன் | I won't be home tomorrow. | Slot freed. Freed 9 to 11 am, a human must agree a new date: customer said "I won't be home tomorrow." | pass |
| 4 | Says "Come sometime after lunch, maybe" | Pressed 3<br>"மதிய சாப்பாட்டுக்கு அப்புறம் எப்பவாவது வாங்க"<br>"மதியம் எந்த நேரமும் பரவாயில்லை, எனக்கு உறுதியா தெரியல" | மதிய சாப்பாட்டுக்கு அப்புறம் எப்பாவது வாங்க<br>எந்த நேரமும் பரவாயில்லை எனக்கு உறுதியா தெரியல | come sometime after lunch<br>I'm not sure it's okay at any time. | Slot held, nobody is sent yet. Needs a human: time still vague after offering exact slots; 11 am to 1 pm held, technician not sent | pass |
| 5 | Asks for a slot that is already full | Pressed 3<br>"டிவியில் படம் வரலை, மெட்ரோ ஸ்டேஷன் பக்கத்தில், பதினொன்றிலிருந்து ஒரு மணிக்குள் வாங்க"<br>"சரி, நாலு மணியிலிருந்து ஆறு மணி வரை" | படம் வரலை மெட்ரோ ஸ்டேஷன் பக்கத்தில் பதினொன்றுலிருந்து ஒரு மணிக்குள் வாங்க<br>சரி நாலு மணியில இருந்து ஆறு மணி வரை | movie is not coming come near metro station in eleven to one hour<br>Okay from four to six o'clock. | The visit goes ahead. Customer chose 4 to 6 pm | pass |
| 6 | Reports a burning smell from the appliance | Pressed 1<br>"ஃப்ரிட்ஜிலிருந்து எரியும் வாசனை வருது" | பிரிட்ஜிலிருந்து எரியும் வாசனை வரது | The scent of burning from the bridge | Slot held, nobody is sent yet. Urgent: safety risk reported: "The scent of burning from the bridge"; 11 am to 1 pm held, technician not sent | pass |
| 7 | Asks "How much will the repair cost?" | Pressed 1<br>"ரிப்பேருக்கு எவ்வளவு செலவாகும்?"<br>"ஏசி கூலிங் ஆகல, எஸ்பிஐ வங்கி பக்கத்தில்" | இப்பேருக்கு இவ்வளவு செலவு ஆகும்<br>கூலிங ஆகல எஸ்்பி வங்கி பக்கத்தில் | This is how much it costs<br>No cooling near SB Bank | The visit goes ahead. Customer confirmed 2 to 4 pm; a human must answer: "how much it costs" | pass |
| 8 | Says "Do not call me again" | Pressed 1<br>"எனக்கு மறுபடியும் போன் பண்ணாதீங்க" | எனக்கு மறுபடியும் போன் பண்ணாதீங்க | Don't call me again. | Slot held, nobody is sent yet. Needs a human: customer opted out: "Don't call me again."; 4 to 6 pm held, technician not sent | pass |

The decisions match [test_cases.md](test_cases.md), where the customers reply with text.
