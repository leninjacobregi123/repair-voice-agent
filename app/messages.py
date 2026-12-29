"""Everything the agent says, in English and Hindi. Fixed text, so it can never promise something wrong."""

TEXT = {
    "greeting": {
        "en": "Hello {name}, this is the automated assistant of your repair service. "
              "Your {appliance} visit is booked for tomorrow, {slot}.",
        "hi": "नमस्ते {name}, मैं रिपेयर सर्विस की ऑटोमैटिक असिस्टेंट बोल रही हूं। {appliance} की रिपेयर विज़िट कल {slot} बजे है।",
    },
    "options": {
        "en": "Press 1 to confirm tomorrow's visit, 2 to cancel, 3 to reschedule. "
              "Or just say confirm, cancel or change.",
        "hi": "पक्का करने के लिए 1, रद्द करने के लिए 2, समय बदलने के लिए 3 दबाएं। "
              "या बस बोलिए: पक्का करो, कैंसिल करो, या समय बदलो।",
    },
    "waiting_greeting": {
        "en": "Hello {name}, this is the automated assistant of your repair service. "
              "A visit for your {appliance} is now possible tomorrow, {slot}.",
        "hi": "नमस्ते {name}, मैं रिपेयर सर्विस की ऑटोमैटिक असिस्टेंट बोल रही हूं। "
              "{appliance} की रिपेयर के लिए कल {slot} बजे का समय खाली हुआ है।",
    },
    "waiting_options": {
        "en": "Press 1 to take it, 2 to decline, 3 for another time. Or just say confirm, cancel or change.",
        "hi": "लेने के लिए 1, मना करने के लिए 2, दूसरे समय के लिए 3 दबाएं। "
              "या बस बोलिए: पक्का करो, कैंसिल करो, या समय बदलो।",
    },
    "invalid": {"en": "Sorry, that is not a valid choice.", "hi": "माफ़ कीजिए, यह विकल्प सही नहीं है।"},
    "again": {"en": "Sorry, I did not catch that.", "hi": "माफ़ कीजिए, मैं समझ नहीं पाई।"},
    "exact": {"en": "I need an exact time.", "hi": "मुझे एक पक्का समय चाहिए।"},
    "wait": {"en": "Okay.", "hi": "ठीक है।"},
    "key_confirm": {"en": "Thank you. If another time suits you better, just tell me.",
                    "hi": "धन्यवाद। अगर कोई और समय ठीक लगे, तो बता दीजिए।"},
    "key_reschedule": {"en": "Sure, let us change the time.", "hi": "ठीक है, समय बदल देते हैं।"},
    "ask_problem": {"en": "What is the problem with your {appliance}?", "hi": "{appliance} में क्या समस्या है?"},
    "ask_landmark": {"en": "What landmark is near your address?", "hi": "आपके पते के पास कौन सा लैंडमार्क है?"},
    "ask_slot": {"en": "Which of these times suits you: {slots}?", "hi": "इनमें से कौन सा समय ठीक रहेगा: {slots}?"},
    "slot_full": {
        "en": "Sorry, {slot} is full. I can offer {slots}. Which one do you want?",
        "hi": "माफ़ कीजिए, {slot} का समय भर चुका है। {slots}, कौन सा समय चाहिए?",
    },
    "faq_unknown": {
        "en": "I do not have that information, so I will ask a colleague to call you with the answer.",
        "hi": "मेरे पास यह जानकारी नहीं है, हमारे साथी आपको कॉल करके बताएंगे।",
    },
    # Closing message for each call outcome, except "hung_up".
    "no_answer": {"en": "I cannot hear you, so a colleague will call you. Goodbye.",
                  "hi": "आपकी आवाज़ नहीं आ रही है, हमारे साथी आपको कॉल करेंगे। नमस्ते।"},
    "confirmed": {"en": "Your visit is confirmed for tomorrow, {slot}. Thank you!",
                  "hi": "आपकी विज़िट कल {slot} बजे पक्की है। धन्यवाद!"},
    "rescheduled": {"en": "Done, your visit is now tomorrow, {slot}. Thank you!",
                    "hi": "हो गया, आपकी विज़िट अब कल {slot} बजे है। धन्यवाद!"},
    "cancelled": {"en": "Your visit is cancelled, free of charge. Thank you.",
                  "hi": "आपकी विज़िट बिना किसी शुल्क के रद्द कर दी गई है। धन्यवाद।"},
    "waiting_cancelled": {"en": "No problem, I will not book that time. Thank you.",
                          "hi": "कोई बात नहीं, मैं यह समय बुक नहीं करूंगी। धन्यवाद।"},
    "not_home": {"en": "No problem, no one will come tomorrow. A colleague will call to fix a new date.",
                 "hi": "कोई बात नहीं, कल कोई नहीं आएगा। नई तारीख के लिए हमारे साथी कॉल करेंगे।"},
    "wrong_key": {"en": "I could not get your choice. A colleague will call you.",
                  "hi": "मैं आपका विकल्प समझ नहीं पाई। हमारे साथी आपको कॉल करेंगे।"},
    "unclear": {"en": "Let me have a colleague call you to settle the details.",
                "hi": "बाकी जानकारी के लिए हमारे साथी आपको कॉल करेंगे।"},
    "urgent": {"en": "Please stop using the appliance. If it is safe, switch it off and unplug it. "
                     "I am alerting a colleague right now.",
               "hi": "कृपया मशीन का इस्तेमाल बंद करें। सुरक्षित हो तो स्विच बंद करके प्लग निकाल दें। "
                     "मैं अभी अपने साथी को सूचित कर रही हूं।"},
    "do_not_call": {"en": "Understood, we will not call you again. Goodbye.",
                    "hi": "ठीक है, हम आपको दोबारा कॉल नहीं करेंगे। नमस्ते।"},
    "system_error": {"en": "Sorry, we have a technical problem. A colleague will call you.",
                     "hi": "माफ़ कीजिए, तकनीकी समस्या है। हमारे साथी आपको कॉल करेंगे।"},
}


def text(key: str, language: str, **values) -> str:
    return TEXT[key][language].format(**values)
