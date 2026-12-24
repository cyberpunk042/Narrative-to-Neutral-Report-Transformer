"""The built-in profiles: what each one adds, and what none of them may do."""

import pytest

from factualreport import Engine, Options, load_adapter
from ntnrt.pipelines import PROFILES

TEXT = "The slumlord evicted us. There was mold in the bathroom and no heat for weeks."


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.mark.parametrize("name", [p for p in PROFILES if p != "base"])
def test_every_profile_loads(name):
    """'base' is a backwards-compatible alias for law_enforcement; its
    ruleset names the profile it redirects to."""
    adapter = load_adapter(name)
    assert adapter.name == name
    assert adapter.version
    assert adapter.fingerprint.startswith("sha256:")


def test_base_is_the_law_enforcement_alias():
    assert load_adapter("base").name == "law_enforcement"


def test_housing_is_a_real_profile(engine):
    """B5: the second domain ships with the package, like police does."""
    housing = load_adapter("housing")
    assert (housing.name, housing.version) == ("housing", "1.0")
    by_name = engine.run(TEXT, Options(profile="housing"))
    by_adapter = engine.run(TEXT, Options(profile=housing))
    assert by_name.text == by_adapter.text
    assert by_name.record.rules["profile"] == "housing"


def test_housing_neutralizes_its_own_vocabulary(engine):
    """The rule fires on the narrative; the report's own sections keep the
    narrator's word where the rules changed it (ORIGINAL WORDING)."""
    text = "The slumlord raised my rent twice."
    standard = engine.run(text, Options(profile="standard", mode="raw")).text
    housing = engine.run(text, Options(profile="housing", mode="raw")).text
    assert "slumlord" in standard, "the standard rules do not know this word"
    assert "slumlord" not in housing and "landlord" in housing


def test_housing_keeps_the_facts(engine):
    """A legal finding is marked, never softened away: the original word is kept."""
    text = "My landlord evicted me after I filed a complaint."
    housing = engine.run(text, Options(profile="housing")).text
    assert "evicted" in housing, "ORIGINAL WORDING must keep the narrator's word"
    assert "locked out" in housing, "the narrative states the act"
    raw = engine.run(text, Options(profile="housing", mode="raw")).text
    assert "locked out" in raw and "evicted" not in raw


def test_housing_does_not_change_the_police_report(engine):
    """Housing adds vocabulary; it does not remove the standard core, and it
    does not borrow the police rules: 'cop' is neutralized only where the
    police domain is loaded."""
    text = "The cop grabbed me for no reason."
    police = engine.run(text, Options(profile="law_enforcement", mode="raw")).text
    housing = engine.run(text, Options(profile="housing", mode="raw")).text
    standard = engine.run(text, Options(profile="standard", mode="raw")).text
    assert "cop" not in police, "law enforcement neutralizes 'cop'"
    assert "cop" in housing, "housing does not borrow the police rules"
    # The standard core is shared: whatever standard neutralizes, housing keeps
    assert "grabbed" in housing and "grabbed" in standard


def test_an_outside_adapter_cannot_use_a_built_in_name(write_tmp):
    """A file from outside may not take the name of a built-in profile."""
    path = write_tmp(
        'profile: {id: housing, version: "1.0", description: x}\n'
        "extends: standard\n"
        "rules: []\n"
    )
    with pytest.raises(ValueError, match="taken by a built-in"):
        load_adapter(path)


@pytest.fixture
def write_tmp(tmp_path):
    def write(content, name="outside.yaml"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path
    return write
