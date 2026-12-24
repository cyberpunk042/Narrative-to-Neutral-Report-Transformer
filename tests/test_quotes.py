"""Nothing NTNRT does may change what someone is quoted as saying."""

import pytest

from ntnrt.core.context import TransformRequest
from ntnrt.core.engine import Engine
from ntnrt.nlp.quotes import find_quotes, straighten_quotes
from ntnrt.pipelines import setup_default_pipeline


@pytest.fixture(scope="module")
def engine():
    eng = Engine()
    setup_default_pipeline(eng)
    return eng


def report(engine, text):
    return engine.transform(TransformRequest(text=text), "default").rendered_text


def narrative(text: str) -> str:
    return text.split("Review for accuracy.", 1)[1].replace("═", "").strip()


QUOTES = [
    "The cop wanted to kill me",                   # p72: intent
    "They were ready to shoot me",                 # p72: threat
    "This is police brutality",                    # p72: legal
    "I was terrified, you thug cop!",              # p72: invective, p75: wording
    "Call the cops!",                              # p75
    "He spoke loudly.",                            # p75
    "No no, I said no , stop... please",           # p70 and p75: punctuation, repeats
    "I was innocent. They slammed me for no reason.",  # policy rules, two sentences
]


@pytest.mark.integration
@pytest.mark.parametrize("marks", ['""', "“”", "''", "‘’"])
@pytest.mark.parametrize("quote", QUOTES)
def test_quote_is_never_edited(engine, quote, marks):
    result = report(engine, f"He yelled {marks[0]}{quote}{marks[1]} at them.")
    straight = '"' if marks in ('""', "“”") else "'"
    assert f"He yelled {straight}{quote}{straight} at them." in narrative(result)
    assert "-- reporter" not in result


@pytest.mark.integration
@pytest.mark.parametrize(
    ("text", "neutral"),
    [
        # Apostrophes are not quotation marks
        ("I didn't see the brutal cop who wasn't there.", "I didn't see the officer who wasn't there."),
        ("I didn’t see the brutal cop.", "I didn't see the officer."),
        # Words outside the quote are still neutralized
        ('He yelled "Stop, cop!" The brutal cops left.', 'He yelled "Stop, cop!" The officers left.'),
        # A missing mark must not protect the rest of the story
        ('He said "stop. The brutal cop left.', 'He said "stop. The officer left.'),
    ],
)
def test_text_outside_quotes_is_neutralized(engine, text, neutral):
    assert narrative(report(engine, text)) == neutral


@pytest.mark.parametrize(
    ("text", "quotes"),
    [
        ('He said "one" and "two".', ["one", "two"]),
        ("He said 'I don't know' to me.", ["I don't know"]),
        ("He said \"they called me 'thug'\".", ["they called me 'thug'"]),
        ("Smith's partner took Marcus's phone.", []),
        ("The officers' car hit my parents' house.", []),
        ('He said "stop. Then "go" and left.', ["go"]),
        ('He said "stop.\n\nShe said "go".', ["go"]),
        ('Empty "" here.', []),
    ],
)
def test_find_quotes(text, quotes):
    assert [text[start:end] for start, end in find_quotes(text)] == quotes


def test_straightening_keeps_offsets():
    text = "“I don’t know” ‘x’"
    assert straighten_quotes(text) == "\"I don't know\" 'x'"
    assert len(straighten_quotes(text)) == len(text)
