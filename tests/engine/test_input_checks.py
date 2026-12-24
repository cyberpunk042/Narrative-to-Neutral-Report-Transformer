"""The Engine refuses what it cannot read. All sentences are invented."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from factualreport import Engine, Options
from ntnrt.nlp.language import can_read, find_foreign

ROOT = Path(__file__).parents[2]
SPANISH = "El agente me empujó contra la pared y me robó la cartera."
MIXED = "Officer Smith grabbed my arm. {} Then I called my sister."

FOREIGN = {
    "Spanish": SPANISH,
    "Spanish without accents": "El policia me golpeo y me quito el telefono.",
    "French": "L'agent Tremblay m'a poussé. Je n'ai rien fait.",
    "German": "Der Polizist hat mich brutal geschlagen.",
    "Portuguese": "O policial me empurrou contra a parede e pegou minha carteira.",
    "Italian": "L'agente mi ha spinto contro il muro e mi ha preso il portafoglio.",
    "Dutch": "De agent duwde mij tegen de muur en pakte mijn portemonnee.",
    "Polish": "Policjant popchnął mnie na ścianę i zabrał mi portfel.",
    "Tagalog": "Itinulak ako ng pulis sa pader at kinuha ang pitaka ko.",
    "Haitian Creole": "Polisye a pouse m kont mi an epi li pran bous mwen.",
    "Russian": "Полицейский толкнул меня к стене и забрал кошелёк.",
    "Chinese": "警察把我推到墙上，拿走了我的钱包。",
    "Arabic": "دفعني الشرطي إلى الحائط وأخذ محفظتي.",
    "capitals": SPANISH.upper(),
}

ENGLISH = [
    "He hit me.",
    "I left.",
    "HE HIT ME AND TOOK MY WALLET.",
    "Slapped twice.",
    # A sure guess, and wrong
    "The door was open.",
    "He hit me. Mark my words.",
    "Boss yelled at staff.",
    "i dont kno y he hit me lol",
    # Written by people who learned English later
    "He grab me and he push me to the wall, I am no do nothing.",
    "Boss say me go home, no pay me two week. I ask why, he shout.",
    "Police come my house, take my son, I no understand why.",
    "Yesterday the man he hit to me in the face and I have call the police.",
    "My landlord he not fix the heating since January, always he say tomorrow.",
    # Names from everywhere
    "Juan Carlos Rodriguez hit Jean-Pierre Tremblay.",
    "Officer Juan Carlos Rodriguez, Maria Lopez and Jean-Pierre Tremblay were there.",
    "Nguyen Van Anh and Oluwaseun Adeyemi saw Officer Kowalczyk push me on Rue Saint-Denis.",
    'He said "no me toques, vete de aquí, no te quiero ver más" and hit me.',
]


@pytest.fixture(scope="module")
def engine():
    return Engine()


def codes(report):
    return [d.code for d in report.diagnostics]


@pytest.mark.parametrize("text", FOREIGN.values(), ids=FOREIGN.keys())
@pytest.mark.parametrize("options", [Options(), Options(mode="raw"), Options(clean_report=True)],
                         ids=["report", "raw", "clean"])
def test_another_language_is_refused(engine, text, options):
    report = engine.run(text, options)
    assert (report.status, codes(report)) == ("refused", ["LANGUAGE_NOT_SUPPORTED"])
    assert report.text == "" and report.data.sections == [] and report.record.steps == []


def test_the_victim_does_not_become_the_thief(engine):
    report = engine.run(SPANISH)
    assert "Spanish" in report.diagnostics[0].message
    assert "Reporter" not in report.to_json()


@pytest.mark.parametrize("text", ENGLISH)
def test_english_is_never_refused(engine, text):
    report = engine.run(text)
    assert report.status == "success" and report.text
    assert "SENTENCE_NOT_ANALYZED" not in codes(report)


def test_no_invented_narrative_is_touched():
    for narrative in yaml.safe_load((ROOT / "data/narratives/narratives.yaml").read_text(encoding="utf-8")):
        assert can_read(narrative["text"]) is None and find_foreign(narrative["text"]) == []


@pytest.mark.parametrize("text", ["No.", "12345", "?!"])
def test_a_text_that_does_not_tell_gives_a_warning(engine, text):
    report = engine.run(text)
    assert report.status != "refused" and "LANGUAGE_UNCLEAR" in codes(report)


@pytest.mark.parametrize("mode", ["report", "structured", "raw"])
@pytest.mark.parametrize("sentence", [
    "Me robó la cartera y se fue.", "Il m'a frappé deux fois au visage.", FOREIGN["German"], FOREIGN["Chinese"],
])
def test_one_foreign_sentence_is_kept_and_not_analyzed(engine, sentence, mode):
    report = engine.run(MIXED.format(sentence), Options(mode=mode))
    assert report.status == "success" and "SENTENCE_NOT_ANALYZED" in codes(report)
    assert MIXED.format(sentence) in report.text, "word for word and in its place"
    assert [s.text for s in report.result.segments] == [
        "Officer Smith grabbed my arm.", sentence, "Then I called my sister."]
    sections = {s.id: [i.text for i in s.items] for s in report.data.sections}
    if mode != "raw":
        assert sections.pop("not_analyzed") == [sentence]
        assert sections.pop("narrative") == [MIXED.format(sentence)]
        assert "Officer Smith grabbed Reporter's arm." in sections["observed_events"]
        for word in ("robó", "frappé", "geschlagen", "钱包"):
            assert word not in json.dumps(sections, ensure_ascii=False)


@pytest.mark.parametrize("text", [
    f"{FOREIGN['German']} Officer Smith grabbed my arm. Then I called my sister and my brother.",
    f"Officer Smith grabbed my arm. Then I called my sister and my brother.\n\n{FOREIGN['German']}",
])
def test_a_foreign_sentence_at_the_start_or_the_end(engine, text):
    report = engine.run(text)
    assert report.status == "success"
    assert " ".join(text.split()) in " ".join(report.text.split())


def test_nothing_changes_for_the_sentences_around_it(engine):
    with_it = engine.run(MIXED.format(FOREIGN["German"]))
    without = engine.run(MIXED.replace("{} ", ""))
    events = [[(e.description, e.factuality) for e in r.result.events] for r in (with_it, without)]
    assert events[0] == events[1] and events[0]


def test_a_mostly_foreign_text_is_refused(engine):
    text = f"I left. {FOREIGN['French']} Il m'a frappé deux fois au visage. J'ai appelé la police."
    assert engine.run(text).status == "refused"


def test_a_clean_report_leaves_the_sentence_out(engine):
    report = engine.run(MIXED.format("Greg Hanson m'a frappé deux fois au visage."), Options(clean_report=True))
    everything = report.to_json() + report.result.model_dump_json() + report.source
    assert not [word for word in ("Hanson", "Greg", "frappé") if word in everything]
    assert "Sentences in another language were left out" in report.text
    assert "Officer 1 grabbed" in report.text


@pytest.mark.parametrize("text", ["", "   ", "\n\n"])
def test_no_text_is_refused(engine, text):
    report = engine.run(text)
    assert (report.status, codes(report)) == ("refused", ["EMPTY_INPUT"])


def test_a_long_text_is_refused_before_it_costs_time():
    text = "Officer Smith grabbed my arm. " * 4
    assert Engine(max_characters=len(text)).run(text).status == "success"
    report = Engine(max_characters=len(text) - 1).run(text)
    assert (report.status, codes(report)) == ("refused", ["INPUT_TOO_LONG"])
    assert Engine().run("I left. " * 12_501).status == "refused"


@pytest.mark.parametrize("wrong", [None, 5, b"I left.", ["I left."]])
def test_something_that_is_not_text_is_an_error(engine, wrong):
    with pytest.raises(TypeError, match="must be a str"):
        engine.run(wrong)


def test_checks_can_run_at_the_same_moment(engine):
    texts = [SPANISH, "He hit me.", MIXED.format(FOREIGN["German"]), FOREIGN["French"]] * 5
    with ThreadPoolExecutor(4) as pool:
        assert [r.status for r in pool.map(engine.run, texts)] == ["refused", "success", "success", "refused"] * 5
