"""The language files: every file must be complete, and the menu words of each language must be understood."""
import re

import pytest

from app import config, downloads, languages, rag, seed
from app.languages import LANGUAGES, menu_choice, names_danger, plain, text
from app.translation import to_english
from app.understanding import understand

ENGLISH = LANGUAGES["en"]
SCRIPTS = {"hi": "ऀ-ॿ", "mr": "ऀ-ॿ", "ne": "ऀ-ॿ", "bn": "ঀ-৿", "pa": "਀-੿", "gu": "઀-૿", "or": "଀-୿", "ta": "஀-௿",
           "te": "ఀ-౿", "kn": "ಀ-೿", "ml": "ഀ-ൿ", "ur": "؀-ۿ", "as": "ঀ-৿", "en": "A-Za-z"}
CUSTOMERS = {row[1] for row in seed.BOOKED + seed.WAITING}
every_language = pytest.mark.parametrize("code", LANGUAGES)


def values(part):
    return part.values() if isinstance(part, dict) else [part]


@every_language
def test_every_file_is_complete(code):
    pack = LANGUAGES[code]
    for part in ("say", "faq", "slots", "appliances", "screen", "menu"):
        assert pack[part].keys() == ENGLISH[part].keys(), part
    assert code == "en" or pack["names"].keys() == CUSTOMERS
    for part in ("say", "faq"):
        for key, sentence in pack[part].items():
            assert sorted(re.findall(r"{\w+}", sentence)) == sorted(re.findall(r"{\w+}", ENGLISH[part][key])), key


@every_language
def test_nothing_is_left_untranslated(code):
    """Every sentence is in the script of its language, so the voice can read it. UPI and AC are fine."""
    pack = LANGUAGES[code]
    for part in ("name", "greeting", "say", "faq", "slots", "names", "appliances", "screen"):
        for sentence in values(pack[part]):
            assert re.search(f"[{SCRIPTS[code]}]", sentence), sentence
            if code != "en":
                assert not re.search(r"[a-z]{3}", re.sub(r"{\w+}", "", sentence)), sentence


@every_language
def test_all_sentences_can_be_spoken(code):
    """Fill in every sentence with every customer, appliance and time. No placeholder may be left."""
    for name, appliance in zip(CUSTOMERS, list(ENGLISH["appliances"]) * 3):
        for key in [*ENGLISH["say"], *ENGLISH["faq"]]:
            said = text(key, code, name=name, appliance=appliance, slot="09-11", slots=["11-13", "16-18"])
            assert "{" not in said and "09-11" not in said and "None" not in said


def test_the_faq_is_translated_completely():
    titles = {line[3:] for line in (config.ROOT / "data" / "faq.md").read_text().splitlines() if line.startswith("## ")}
    assert titles - {rag.NOT_HERE} == set(ENGLISH["faq"])


@every_language
def test_every_menu_word_means_exactly_one_choice(code):
    for choice, words in LANGUAGES[code]["menu"].items():
        for word in words if choice != "filler" else []:
            expected = None if choice == "no_choice" else choice
            assert menu_choice(word, code) == expected, word
            assert menu_choice(f"{word}.", code) == expected, word


@every_language
def test_the_agent_asks_for_words_that_it_understands(code):
    for prompt in ("options", "waiting_options"):
        for choice, words in languages.menu_words(code).items():
            assert choice == "no_choice" or any(word in languages.plain(LANGUAGES[code]["say"][prompt]) for word in words), (prompt, choice)


@pytest.mark.parametrize("reply, language, choice", [
    ("Yes, please", "en", "confirm"), ("please cancel it", "en", "cancel"), ("Number three.", "en", "reschedule"),
    ("I want to change my time", "en", "reschedule"), ("हां जी", "hi", "confirm"), ("कैंसिल कर दो", "hi", "cancel"),
    ("समय बदलना है", "hi", "reschedule"),
    ("yes but I will not be home", "en", None), ("do not cancel", "en", None), ("yes but come at 4", "en", None),
    ("do not call me again", "en", None), ("one or two", "en", None), ("कैंसिल मत करो", "hi", None),
])
def test_spoken_menu_choice(reply, language, choice):
    assert menu_choice(reply, language) == choice


@pytest.mark.parametrize("reply, language", [
    ("मशीन से जलने की बदबू आ रही है", "hi"), ("ஃப்ரிட்ஜிலிருந்து புகை வருது", "ta"), ("ఫ్రిజ్ నుంచి పొగ వస్తోంది", "te"),
    ("ಫ್ರಿಡ್ಜ್‌ನಿಂದ ಹೊಗೆ ಬರುತ್ತಿದೆ", "kn"), ("ഫ്രിഡ്ജിൽ നിന്ന് പുക വരുന്നു", "ml"), ("ফ্রিজ থেকে ধোঁয়া বের হচ্ছে", "bn"),
    ("فریج سے دھواں نکل رہا ہے", "ur"),
])
def test_danger_words_in_the_customers_own_language(reply, language):
    assert names_danger(reply, language)


def test_a_danger_is_found_if_the_recogniser_leaves_out_a_space():
    """ "It gives a shock if I touch the machine": the words for "touch" and "shock" were written as one. """
    assert names_danger("മെഷീൻ തൊട്ടാൽഷോക്ക് അടിക്കുന്നു", "ml")
    assert not names_danger("near Newton fire station", "en")  # "on fire" is not in there


def test_typical_mishearings_are_corrected():
    assert to_english("The sea is not cooling, near the sea.", "en") == "The AC is not cooling, near the sea."
    assert to_english("A sea is not cooling, near Esbi bank", "en") == "AC is not cooling, near SBI bank"


@pytest.mark.parametrize("reply, language, slot", [
    ("میٹرو اسٹیشن کے پاس گیارہ سے ایک بجے آئیے", "ur", "11-13"), ("ਗਿਆਰਾਂ ਤੋਂ ਇੱਕ ਵਜੇ ਆਓ", "pa", "11-13"),
    ("ठ छ चारदेखि छ बजे", "ne", "16-18"),  # half of "okay" was lost, and the rest is also the word for six
])
def test_a_time_survives_the_translation(reply, language, slot):
    if not downloads.installed(language):
        pytest.skip("the models are not downloaded")
    assert understand(to_english(reply, language), "time").slot == slot


def test_typed_latin_letters_are_not_sent_to_the_translator():
    assert to_english("Microwave se chingari nikal rahi hai", "hi") == "Microwave se chingari nikal rahi hai"


@every_language
def test_the_phrases_that_end_a_call(code):
    """The recogniser searches for them in the sound, so the replies of test case 3 and of "do not call" need one."""
    phrases, cases = [plain(phrase) for phrase in LANGUAGES[code]["ends_call"]], LANGUAGES[code]["cases"]
    for reply in ("Actually, I will not be home", "Do not call me again"):
        assert any(phrase in plain(cases.get(reply, reply)) for phrase in phrases), reply


def test_names_and_places_are_no_danger():
    assert not names_danger("जलना रोड के पास", "hi") and not languages.names_danger("फ्रिज की लाइट नहीं जल रही है", "hi")
