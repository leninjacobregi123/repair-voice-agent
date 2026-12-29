"""Rules that read a reply without the LLM. Many inputs are real speech recognition output."""
import pytest

from app import rules


@pytest.mark.parametrize("text, slot", [
    ("2 to 4", "14-16"), ("come 11-13", "11-13"), ("subah 9 se 11 baje", "09-11"), ("शाम ४ से ६ बजे", "16-18"),
    ("2 pm to 4 pm", "14-16"), ("Two to four", "14-16"), ("426", "16-18"), ("224", "14-16"),
    ("दोपहर 2:00 से 4:00 बजे", "14-16"), ("दोपहर दो से चार बजे", "14-16"), ("from 11 to 1", "11-13"),
    ("after lunch", None), ("9 to 11 or 2 to 4", None), ("flat 12, 3 to 7", None), ("दोपहर से पहले", None),
    ("my phone to 4 people", None),
])
def test_exact_slot(text, slot):
    assert rules.exact_slot(text) == slot


@pytest.mark.parametrize("text, slot, said", [
    ("shaam 4 baje aana", "16-18", True), ("around 3 pm", "14-16", True), ("बारह बजे", "11-13", True),
    ("in the morning", "09-11", False), ("flat 12, evening", "16-18", False), ("दोपहर में", "14-16", False),
])
def test_llm_slot_needs_a_spoken_hour(text, slot, said):
    assert rules.names_hour_in(text, slot) is said


@pytest.mark.parametrize("text", [
    "There's a burning smell", "मशीन से जलने के बदबु ए रही है", "मशीन से जलने की बदबू आ रही है",
    "switch se dhua nikal raha", "प्लग से स्पार्क आ रहा है", "smoke is coming out", "kuch jal raha hai",
    "fridge chhune se jhatka lagta hai", "फ्रिज छूने पर झटका लगता है", "मशीन में करंट आ रहा है",
    "AC se jali hui smell aa rahi hai", "light ke paas jalne ki badbu", "light ka switch jal raha hai",
    "लाइट का तार जल रहा है",
])
def test_danger_survives_mishearing(text):
    assert rules.is_dangerous(text)


@pytest.mark.parametrize("text", [
    "fridge is not cooling", "पानी नहीं आ रहा", "jaldi aao", "smart TV is dead", "near Jalna Road",
    "फ्रिज की लाइट नहीं जल रही है", "purifier ki red light jal rahi hai", "मशीन में करंट नहीं आ रहा",
])
def test_normal_problems_are_not_urgent(text):
    assert not rules.is_dangerous(text)


@pytest.mark.parametrize("text, choice", [
    ("one", "confirm"), ("एक", "confirm"), ("yes confirm", "confirm"), ("हां जी", "confirm"),
    ("कन्फर्म कर दो", "confirm"), ("two", "cancel"), ("please cancel it", "cancel"), ("कैंसिल करना है", "cancel"),
    ("दो", "cancel"), ("रदद करो", "cancel"), ("पक्का करा", "confirm"), ("Number one", "confirm"),
    ("समय बदलो", "reschedule"), ("Three.", "reschedule"), ("समय बदलना है", "reschedule"),
    ("change my time", "reschedule"),
    ("yes but I will not be home", None), ("do not cancel", None), ("yes but come at 4", None),
    ("do not call me again", None), ("hello who is this", None), ("one or two", None),
])
def test_spoken_menu_choice(text, choice):
    assert rules.menu_choice(text) == choice


@pytest.mark.parametrize("text, offered, slot", [
    ("the evening one", ["14-16", "16-18"], "16-18"), ("शाम वाला", ["14-16", "16-18"], "16-18"),
    ("शम वाला", ["14-16", "16-18"], "16-18"),
    ("the first one", ["14-16", "16-18"], "14-16"), ("दूसरा", ["14-16", "16-18"], "16-18"),
    ("evening", ["09-11", "14-16"], None), ("दोपहर", ["11-13", "14-16"], None),
    ("any time in the afternoon, I am not sure", ["14-16", "16-18"], None),
    ("not the first one", ["14-16", "16-18"], None),
    ("come sometime after lunch maybe", ["14-16", "16-18"], None), ("the evening one", [], None),
])
def test_choice_from_offered_slots(text, offered, slot):
    assert rules.chosen_from_offer(text, offered) == slot
