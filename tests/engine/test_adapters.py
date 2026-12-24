"""Domain adapters: police comes with the package, others from a file."""

import json
import shutil

import pytest

from factualreport import Engine, Options, load_adapter

TEXT = "The slumlord brutally grabbed my arm. The slumlord stole my wallet. I did not hit Greg Hanson."

HOUSING = """
profile: {id: housing, version: "1.0", description: Complaints between tenants and landlords}
extends: standard
rules:
  - id: housing_slumlord
    match: {type: keyword, patterns: [slumlord]}
    action: replace
    replacement: landlord
"""


@pytest.fixture(scope="module")
def engine():
    return Engine()


@pytest.fixture
def write(tmp_path):
    def file(content, name="housing.yaml"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path
    return file


def test_police_loads_like_any_adapter(engine):
    police = load_adapter("law_enforcement")
    assert (police.name, police.version) == ("law_enforcement", "2.0")
    by_adapter, by_name, by_default = (
        engine.run("The cop grabbed me.", options)
        for options in (Options(profile=police), Options(profile="law_enforcement"), Options())
    )
    assert by_adapter.text == by_name.text == by_default.text
    assert by_adapter.record.rules == by_default.record.rules


def test_an_adapter_adds_to_the_standard_rules(engine, write):
    narrative = {
        name: engine.run(TEXT, Options(mode="raw", profile=profile)).text
        for name, profile in (("standard", "standard"), ("housing", load_adapter(write(HOUSING))))
    }
    assert "slumlord" in narrative["standard"]
    assert "slumlord" not in narrative["housing"] and "landlord" in narrative["housing"]
    for word in ("brutally", "stole"):
        assert word not in narrative["housing"], "the standard rules still apply"
    assert "I did not hit Greg Hanson." in narrative["housing"]


def test_the_record_names_the_adapter_and_not_its_file(engine, write):
    adapter = load_adapter(write(HOUSING))
    report = engine.run(TEXT, Options(profile=adapter))
    assert report.record.rules == {"profile": "housing", "fingerprint": adapter.fingerprint}
    assert report.record.options["profile"] == "housing"
    assert report.record.versions["rules"] == "1.0"
    assert str(write(HOUSING).parent) not in report.to_json()


def test_the_fingerprint_depends_on_the_rules_and_not_on_the_place(write, tmp_path):
    first = load_adapter(write(HOUSING))
    (tmp_path / "elsewhere").mkdir()
    copy = shutil.copy(first.rules, tmp_path / "elsewhere" / "copy.yaml")
    changed = load_adapter(write(HOUSING.replace("replacement: landlord", "replacement: owner"), "changed.yaml"))
    assert load_adapter(copy).fingerprint == first.fingerprint != changed.fingerprint


def test_a_clean_report_and_the_format_do_not_depend_on_the_adapter(engine, write):
    report = engine.run(TEXT, Options(profile=load_adapter(write(HOUSING)), clean_report=True))
    data = json.loads(report.to_json())
    assert "Hanson" not in report.to_json()
    assert data["format_version"] and data["record"]["writing_models"] == []


def test_an_adapter_can_be_split_into_files(engine, write):
    head, rules = HOUSING.split("rules:\n")
    write("rules:\n" + rules, "words.yaml")
    whole = load_adapter(write(head + "includes: [./words.yaml, _context/injury_context.yaml]\n"))
    assert "landlord" in engine.run(TEXT, Options(mode="raw", profile=whole)).text


@pytest.mark.parametrize("change, message", [
    (("extends: standard", ""), "'extends' must be one of"),
    (("extends: standard", "extends: nothing"), "'extends' must be one of"),
    (("extends: standard", "extends: standard\noverrides: [{id: accuse_stole, enabled: false}]"), "not allowed here: overrides"),
    (("extends: standard", "extends: standard\nai_review: claude"), "not allowed here: ai_review"),
    (("id: housing,", "id: law_enforcement,"), "taken by a built-in"),
    (("id: housing,", "id: 'My Housing',"), "profile.id must be"),
    (('version: "1.0", ', ""), "profile.version is missing"),
    (("housing_slumlord", "accuse_stole"), "used twice"),
    (("action: replace", "action: invent"), "housing_slumlord.*invent"),
    (("    action: replace\n", ""), "housing_slumlord.*'action' is missing"),
    (("[slumlord]", "slumlord"), "must be a list"),
    (("type: keyword, patterns: [slumlord]", "type: regex, patterns: ['(slumlord']"), "housing_slumlord.*pattern"),
    (("rules:", "rules: ["), "not valid YAML"),
])
def test_a_faulty_adapter_is_refused_with_the_reason(write, change, message):
    assert change[0] in HOUSING
    with pytest.raises(ValueError, match=message):
        load_adapter(write(HOUSING.replace(*change)))


def test_a_missing_file_is_an_error(write, tmp_path):
    with pytest.raises(FileNotFoundError):
        load_adapter(tmp_path / "nothing.yaml")
    with pytest.raises(FileNotFoundError):
        load_adapter(write(HOUSING + "includes: [./nothing.yaml]\n"))
    with pytest.raises(FileNotFoundError):
        load_adapter("nothing")
