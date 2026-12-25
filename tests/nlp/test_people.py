"""One label for one person, in every section and in the data."""

import re
from pathlib import Path

import pytest
import yaml

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.pipelines import setup_default_pipeline

pytestmark = pytest.mark.unit

ROOT = Path(__file__).parents[2]
STORIES = yaml.safe_load((ROOT / "data/narratives/narratives.yaml").read_text(encoding="utf-8"))
TRAFFIC_STOP = (
    "Officer Daniel Marsh, badge 4471, pulled me over. His partner, a tall blond woman, stood behind my car. "
    "Marsh told me to get out. He took my wallet. The partner laughed and she grabbed my arm. "
    "The thug pushed me against the hood."
)


@pytest.fixture(scope="module")
def run():
    engine = Engine()
    setup_default_pipeline(engine)
    return lambda text, **kwargs: engine.transform(TransformRequest(text=text, **kwargs), "default")


def parties(result):
    return [line.strip(" •") for line in part(result, "PARTIES").splitlines() if "•" in line]


def part(result, title):
    """The lines of one section, up to the next heading."""
    found = re.search(
        rf"\n{title}[^\n]*\n─+\n(.*?)(?=\n[A-Z][^\na-z]+(?:\([^\n]*)?\n─|\n═|\n─)", result.rendered_text, re.DOTALL)
    return found[1] if found else ""


def acts(result):
    return [(e.actor_label, e.action_verb, e.target_label) for e in result.events]


def test_the_report_and_the_data_name_the_same_people(run):
    result = run(TRAFFIC_STOP)
    assert parties(result) == [
        "Reporter", "Officer Daniel Marsh", "the partner (not named; Officer Daniel Marsh's partner)"]
    events = part(result, "OBSERVED EVENTS")
    assert "• Officer Daniel Marsh took Reporter's wallet." in events
    assert "• The partner grabbed Reporter's arm." in events
    assert "• The partner stood behind Reporter's car." in events
    assert ("Officer Daniel Marsh", "take", None) in acts(result)
    assert ("the partner", "laugh", None) in acts(result)


def test_an_insult_names_nobody(run):
    result = run(TRAFFIC_STOP)
    assert ("The individual", "push", "Reporter") in acts(result)
    assert not any("thug" in (e.label or "") for e in result.entities)


@pytest.mark.parametrize("text", [
    "The suspect ran at me.", "A suspect ran at me.", "The attacker hit me.",
])
def test_nobody_is_called_a_suspect(run, text):
    result = run(text)
    assert not re.search("suspect|attacker", part(result, "OBSERVED EVENTS") + part(result, "PARTIES"))
    assert {e.actor_label for e in result.events} == {"the individual"}


@pytest.mark.parametrize(("text", "badge"), [
    ("Officer Daniel Marsh, badge 4471, pulled me over.", "4471"),
    ("Officer Marsh (badge number 4471) pulled me over.", "4471"),
    ("Badge number 4471, Officer Marsh, pulled me over.", "4471"),
    ("Officer Marsh pulled me over. His badge number was 4471.", "4471"),
    ("Officer Marsh pulled me over. Marsh's badge number was 4471.", "4471"),
    ("Officer Marsh and Officer Cole pulled me over. His badge number was 4471.", None),
    ("Officer Marsh pulled me over. Another officer had badge number 4471.", None),
])
def test_whose_badge_it_is(run, text, badge):
    result = run(text)
    marsh = next(e for e in result.entities if "Marsh" in (e.label or ""))
    assert marsh.badge_number == badge
    assert ("(whose is not certain)" in result.rendered_text) == (badge is None)


@pytest.mark.parametrize(("text", "label"), [
    ("Officer Dana Reyes stopped me. Reyes took my keys.", "Officer Dana Reyes"),
    ("Mr. Victor Hale came in. Hale pushed me.", "Victor Hale"),
    ("Mrs. Holm came in. She pushed me.", "Mrs. Holm"),
    ("Another officer, Sam Doyle, ran over. Doyle pushed me.", "Officer Sam Doyle"),
    ("My manager, Tom Reese, came in. My manager pushed me.", "Tom Reese"),
    ("My friend Ana Silva came in. My friend Lea Roth pushed me.", None),
])
def test_one_label_for_one_person(run, text, label):
    result = run(text)
    people = [e.label for e in result.entities if e.label != "Reporter"]
    if label is None:
        assert people == ["Ana Silva", "Lea Roth"]
        return
    assert people == [label]
    assert {e.actor_label for e in result.events} == {label}
    assert part(result, "OBSERVED EVENTS").count(label) == 2


@pytest.mark.parametrize("text", [
    "Officer Marsh hit me. A guard came over. He took my keys.",
    "Paul Whitaker and Victor Crane came in. He took my keys.",
])
def test_an_open_pronoun_stays_open_everywhere(run, text):
    result = run(text)
    assert '"He" took Reporter\'s keys.' in result.rendered_text
    assert next(e for e in result.events if e.action_verb == "take").actor_label is None
    assert any(u.text == "He" for u in result.uncertainty)
    he = next(m for m in result.mentions if m.text == "He")
    assert he.resolved_entity_id is None


@pytest.mark.parametrize(("text", "event"), [
    ("I gave my keys to Dana Reyes.", "Reporter gave Reporter's keys to Dana Reyes."),
    ("Officers Lopez and Hanson came in. Officer Maria Lopez hit me.", "Officer Maria Lopez hit Reporter."),
])
def test_a_name_is_printed_once(run, text, event):
    assert f"• {event}" in part(run(text), "OBSERVED EVENTS")


def test_their_client_is_nobody_known(run):
    """The one who speaks was only called "he", never introduced."""
    result = run("The firm did not call their client. Then he pushed me.")
    assert "the client" not in [e.label for e in result.entities]
    assert '"He" pushed Reporter.' in part(result, "EVENTS WITH AN UNCLEAR PERSON")


def test_a_sergeant_who_is_then_named_is_listed_once(run):
    result = run("A sergeant arrived. Sergeant Williams, badge 2103, took my keys.")
    assert parties(result) == ["Reporter", "Sergeant Williams"]


def test_mr_and_mrs_webb_are_two_people(run):
    result = run("Mr. Webb and Mrs. Webb came in. Mrs. Webb pushed me. Mr. Webb took my bag.")
    assert parties(result) == ["Reporter", "Mr. Webb", "Mrs. Webb"]
    assert "• Mrs. Webb pushed Reporter." in part(result, "OBSERVED EVENTS")
    assert [e.actor_label for e in result.events if e.action_verb in {"push", "take"}] == ["Mrs. Webb", "Mr. Webb"]


def test_a_trade_is_not_a_surname(run):
    result = run("Officer Baker stopped me. The baker gave me bread.")
    assert [e.actor_label for e in result.events] == ["Officer Baker", "The baker"]


def test_looks_tell_two_people_apart(run):
    """"The officer" would be one label for two people."""
    result = run("Two officers came. The tall officer grabbed me. The short officer took my keys.")
    assert parties(result) == ["Reporter"]
    assert "• The short officer took Reporter's keys." in part(result, "OBSERVED EVENTS")


def test_she_is_not_the_one_who_was_he(run):
    result = run("The driver pushed me. He took my wallet and she filmed him.")
    assert '"She" filmed the driver.' in part(result, "EVENTS WITH AN UNCLEAR PERSON")


def test_two_people_never_share_a_label(run):
    result = run("A man hit me. Another man took my keys. The man left.")
    assert parties(result) == ["Reporter"]
    assert [e.label for e in result.entities] == ["Reporter"]


def test_two_people_called_his_partner_have_no_label(run):
    result = run("Officer Marsh came with his partner. Officer Cole came too. His partner hit me.")
    assert "the partner" not in [e.label for e in result.entities]


def test_her_partner_twice_is_one_person(run):
    result = run("A deputy named Karen Cole and her partner came in. Her partner hit me. The partner left.")
    assert parties(result) == ["Reporter", "Deputy Karen Cole", "the partner (not named; Deputy Karen Cole's partner)"]


def test_an_organization_is_not_a_person(run):
    result = run("The bank closed my account. Lakeside Hospital sent me a bill.")
    assert [e.label for e in result.entities] == ["Reporter"]


def test_a_road_is_not_the_person_with_its_name(run):
    result = run("Officer Marsh stopped me on Marsh Road. He took my keys.")
    assert ("Officer Marsh", "take", None) in acts(result)
    assert "Marsh Road" in result.rendered_text


def test_whose_words(run):
    result = run('I reported him to Constable Reid, who said "We cannot act."')
    assert [s.speaker_label for s in result.speech_acts if s.is_direct_quote] == ["Constable Reid"]


# -- all stories ---------------------------------------------------------------

@pytest.mark.parametrize("clean", [False, True], ids=["names", "clean"])
@pytest.mark.parametrize("story", STORIES, ids=lambda s: s["id"])
def test_one_label_in_every_story(run, story, clean):
    result = run(story["text"], clean_report=clean)
    labels = [e.label or "" for e in result.entities]
    assert len(labels) == len(set(labels))
    names = [label for label in labels if label[0].isupper() and label != "Reporter" and "Reporter's" not in label]

    # No name inside another one: "Lopez" next to "Officer Maria Lopez"
    assert not [(a, b) for a in names for b in names if a != b and set(a.split()) < set(b.split())]

    # Wherever the report itself speaks, a person has the whole label
    printed = "\n".join(part(result, t) for t in ("PARTIES", "OBSERVED EVENTS", "EVENTS WITH AN UNCLEAR PERSON"))
    data = "\n".join(f"{e.actor_label}\n{e.target_label}" for e in result.events)
    if not clean:
        for name in names:
            surname = re.escape(name.split()[-1])
            bare = [w for w in names if w.split()[-1] == name.split()[-1]]
            for text in (printed, data):
                found = len(re.findall(rf"\b{surname}\b", text))
                assert found == sum(text.count(label) for label in bare), (name, text)


@pytest.mark.parametrize("story", STORIES, ids=lambda s: s["id"])
def test_report_and_data_agree_on_who_acted(run, story):
    result = run(story["text"])
    unclear = part(result, "EVENTS WITH AN UNCLEAR PERSON")
    listed = part(result, "OBSERVED EVENTS")
    for event in result.events:
        said = re.match(r"(?:and |but |then )?(he|she) (.+)", event.description, re.IGNORECASE)
        if not said or event.factuality != "asserted":
            continue
        verb = said[2].split()[0]
        if re.search(rf'"{said[1]}" {verb}\b', unclear, re.IGNORECASE):
            assert event.actor_label is None, event.description
        elif re.search(rf"^  • .* {verb}\b", listed, re.MULTILINE):
            assert event.actor_label, event.description
            who = event.actor_label[0].upper() + event.actor_label[1:]
            assert f"{who} {verb}" in listed, event.description
