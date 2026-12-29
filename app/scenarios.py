"""Scripted customers. None = silence. Expected = (call outcome, schedule action, sent to human)."""

# case number: (title, customer id, replies, expected)
CASES = {
    1: ("Presses 7", 1, ["7", "7", "7"], ("wrong_key", "hold", True)),
    2: ("Does not answer", 2, [None, None], ("no_answer", "hold", True)),
    3: ('Presses 1, then says "Actually, I will not be home"', 3,
        ["1", "Actually, I will not be home"], ("not_home", "release", True)),
    4: ('Says "Come sometime after lunch, maybe"', 4,
        ["3", "Come sometime after lunch, maybe", "Any time in the afternoon, I am not sure"],
        ("unclear", "hold", True)),
    5: ("Asks for a slot that is already full", 7,
        ["3", "TV has no picture, near Metro station, come 11 to 1", "Okay, 4 to 6 pm"],
        ("rescheduled", "keep", False)),
    6: ("Reports a burning smell from the appliance", 6,
        ["1", "There is a burning smell from the fridge"], ("urgent", "hold", True)),
    7: ('Asks "How much will the repair cost?"', 8,
        ["1", "How much will the repair cost?", "AC is not cooling, near SBI bank"],
        ("confirmed", "keep", True)),
    8: ('Says "Do not call me again"', 10,
        ["1", "Do not call me again"], ("do_not_call", "hold", True)),
}

# customer id: replies for the full-day demo (10 booked, then 4 waiting)
FULL_DAY = {
    1: ["1", "Washing machine is not spinning, near City Mall, 9 to 11 is fine"],
    2: ["3", "फ्रिज ठंडा नहीं कर रहा है, शिव मंदिर के पास, दोपहर 2 से 4 बजे"],
    3: ["2"],
    4: [None, None],
    5: ["1", "पानी का फिल्टर खराब है, सरकारी स्कूल के सामने"],
    6: ["1", "There is a burning smell from the fridge"],
    7: ["1", "Actually, I will not be home"],
    8: ["1", "How much does an AC gas refill cost?", "AC is not cooling, near SBI bank"],
    9: ["7", "1", "machine se paani leak ho raha hai, Ram mandir ke paas"],
    10: ["1", "Do not call me again"],
    11: ["1", "Fridge is making a loud noise, opposite the post office"],
    12: ["1", "मशीन चालू नहीं हो रही, बस स्टैंड के पास"],
    13: [None, None],
    14: ["1", "AC remote is not working, behind Apollo hospital"],
}
