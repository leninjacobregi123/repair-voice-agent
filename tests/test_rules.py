"""Rules that read a reply without any AI model. The texts are typical translations and speech recognition output."""
import pytest

from app import rules


@pytest.mark.parametrize("text, slot", [
    ("2 to 4", "14-16"), ("come 11-13", "11-13"), ("Come between 9 and 11 in the morning", "09-11"),
    ("4 o'clock to 6 o'clock in the evening", "16-18"), ("2 pm to 4 pm", "14-16"), ("Two to four", "14-16"),
    ("Come from 2:00 to 4:00", "14-16"), ("from 11 to 1", "11-13"), ("eleven a.m. to one p.m.", "11-13"), ("2 se 4 baje", "14-16"),
    ("from 11am to 1pm", "11-13"), ("4pm-6pm", "16-18"), ("11:00am to 1:00pm", "11-13"), ("eleven a. m. to one p. m.", "11-13"),
    ("after lunch", None), ("9 to 11 or 2 to 4", None), ("flat 12, 3 to 7", None), ("before noon", None),
    ("my phone to 4 people", None), ("time: 2 to 4", "14-16"), ("4 : 00 to 6 : 00", "16-18"),
])
def test_exact_slot(text, slot):
    assert rules.exact_slot(text) == slot


@pytest.mark.parametrize("text, slot, said", [
    ("come at 4 in the evening", "16-18", True), ("around 3 pm", "14-16", True), ("at 3pm", "14-16", True), ("twelve o'clock", "11-13", True),
    ("in the morning", "09-11", False), ("flat 12, evening", "16-18", False), ("in the afternoon", "14-16", False),
])
def test_a_slot_from_the_model_needs_a_spoken_hour(text, slot, said):
    assert rules.names_hour_in(text, slot) is said


@pytest.mark.parametrize("text", [
    "There's a burning smell", "Smoke is coming out of the machine", "sparks are coming from the plug",
    "I get a shock when I touch the fridge", "it gives an electric shock", "The wire has burnt", "gas is leaking",
    "the plug caught fire", "I saw flames", "the switch exploded", "it jolts me", "the fridge is smoldering",
    "the light is not burning and there is smoke", "it does not stop burning", "there is a short circuit",
    "current is coming in the fridge body", "I feel current when touching it",
    "Microwave se chingari nikal rahi hai", "jalne ki badbu aa rahi hai", "TV se dhua nikal raha hai",  # typed Hindi
    "gas is leaking", "gas came out of the fridge", "it smells of gas", "gas is flowing out",
])
def test_danger_words(text):
    assert rules.is_dangerous(text)


@pytest.mark.parametrize("text", [
    "fridge is not cooling", "water is not coming", "come quickly", "smart TV is dead", "near the fire station",
    "opposite the fire brigade", "the light does not come on", "water leaks", "the gas refill price",
    "there is no current", "The light is not burning", "the clothes don't smoke properly",  # how a translation may say "off" and "washed"
    "fridge ki light nahi jal rahi", "AC thanda nahi kar raha",
    "the gas is finished", "there is no gas in the AC", "the gas has run out", "the AC is leaking",
])
def test_normal_problems_are_not_urgent(text):
    assert not rules.is_dangerous(text)


@pytest.mark.parametrize("text, offered, slot", [
    ("the evening one", ["14-16", "16-18"], "16-18"), ("the first one", ["14-16", "16-18"], "14-16"),
    ("The second", ["14-16", "16-18"], "16-18"), ("the last one", ["09-11", "14-16", "16-18"], "16-18"),
    ("evening", ["09-11", "14-16"], None), ("the third one", ["11-13", "14-16"], None),
    ("any time in the afternoon, I am not sure", ["14-16", "16-18"], None),
    ("not the first one", ["14-16", "16-18"], None),
    ("come sometime after lunch maybe", ["14-16", "16-18"], None), ("the evening one", [], None),
    # Both ends of a slot are named. The translation does not always say "to" or "between".
    ("at two p. m. by four p. m.", ["14-16", "16-18"], "14-16"), ("after four o'clock before six o'clock", ["14-16", "16-18"], "16-18"),
    ("eleven o'clock then one o'clock before", ["14-16", "16-18"], "11-13"), ("two, four or six", ["14-16", "16-18"], None),
    # A house number is no time.
    ("house number two four, come at five", ["14-16", "16-18"], "16-18"), ("flat number 2 to 4", ["14-16", "16-18"], None),
    # One hour is named. It must fit the part of the day.
    ("come at four in the evening", ["14-16", "16-18"], "16-18"), ("come at twelve in the afternoon", ["14-16", "16-18"], None),
    ("at one in the afternoon", ["14-16", "16-18"], None), ("at one o'clock", ["11-13", "14-16"], "11-13"),
    ("It will run at 9 : 00.", ["11-13", "14-16"], None), ("the one in the evening", ["11-13", "16-18"], "16-18"),
])
def test_choice_from_offered_slots(text, offered, slot):
    assert rules.chosen_from_offer(text, offered) == slot
