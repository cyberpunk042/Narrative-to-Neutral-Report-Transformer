"""With labels, no company keeps its real name because of how its name ends."""

import pytest

from factualreport import Engine, Options


@pytest.fixture(scope="module")
def told():
    engine = Engine()

    def run(text):
        report = engine.run(text, Options(details="separate"))
        return next(s.items[0].text for s in report.data.sections if s.id == "narrative"), report.to_json()
    return run


@pytest.mark.parametrize(("text", "expected", "names"), [
    ("I ordered a sofa from Riverside Furniture Co. on November 5th. I called Riverside Furniture again.",
     "I ordered a sofa from Company 1 on November 5th. I called Company 1 again.", ["Riverside", "Furniture"]),
    ("The Riverside Furniture Company called. Riverside Furniture Co. is late.",
     "Company 1 called. Company 1 is late.", ["Riverside"]),
    ("I worked at Delaney & Co. for years. Delaney & Co. fired me.",
     "I worked at Company 1 for years. Company 1 fired me.", ["Delaney"]),
    ("I paid Harlan Bros. Moving Co. in cash.", "I paid Company 1 in cash.", ["Harlan", "Moving"]),
    ("I sued Baxter Tool Co., Ltd. in 2023.", "I sued Company 1 in 2023.", ["Baxter", "Ltd"]),
    ("My lawyer is at Stone & Reed LLP.", "My lawyer is at Company 1.", ["Stone", "Reed"]),
    ("Hanover Trading Co, which sold it, called me.", "Company 1, which sold it, called me.", ["Hanover"]),
])
def test_the_name_becomes_a_label(told, text, expected, names):
    narrative, data = told(text)
    assert narrative == expected
    assert not [name for name in names if name in data]


@pytest.mark.parametrize(("text", "expected"), [
    ("I called Acme Co. He hung up.", "I called Company 1. He hung up."),
    ("I bought shoes from SoleQuest Inc. He sold them. I hate SoleQuest Inc.",
     "I bought shoes from Company 1. He sold them. I hate Company 1."),
])
def test_the_period_that_ends_a_sentence_stays(told, text, expected):
    assert told(text)[0] == expected


def test_the_owner_is_no_company(told):
    assert told("Bob Miller Co. took my car. Bob Miller hit me.")[0] == "Company 1 took my car. Person 1 hit me."


def test_a_co_worker_is_no_company(told):
    assert "Company" not in told("My co-worker Dana Lee and my Co-Signer were there.")[0]
