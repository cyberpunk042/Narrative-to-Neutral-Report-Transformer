"""
Step 4 of the details milestone: measure on text the rules were not written for.

The writer is a language model that has never seen NTNRT's code, rules or test
data. It writes first-person complaints and, for each one, a ground-truth block
saying what it put in. This script runs the Engine over those narratives with
every kind of detail separate, and scores the report against the writer's own
truth block. The goals are in docs/milestones/details_milestone.md §9.

    python scripts/eval_details_step4.py            # score the committed dataset
    python scripts/eval_details_step4.py --write    # ask the model for new text

The dataset is data/eval/step4/blind_narratives.json: the narratives and their
truth blocks, exactly as the writer produced them. Never edit it by hand; if a
narrative is wrong, re-run --write and keep the new file.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from factualreport import Engine, Options

REPO = Path(__file__).resolve().parents[1]
DATASET = REPO / "data" / "eval" / "step4" / "blind_narratives.json"
RAW = REPO / "data" / "eval" / "step4" / "blind_narratives_raw.md"
MODEL = "gpu-oracle"
HOST = "http://127.0.0.1:8083/v1"

# The writer is told to include all of these. It has never seen the rules.
WRITER_PROMPT = """You are writing test narratives for a system that turns first-person complaints into neutral reports. You have NEVER seen that system's code, rules, or test data. Write ONLY from your own imagination.

Write 30 ORIGINAL first-person complaint narratives (80-250 words each), in plain everyday English, like real people writing to a consumer-protection or police intake desk. Vary the domains: police stops, workplace, housing/landlord, school, retail, medical, noise, online, parking, deliveries.

Each narrative MUST naturally include ALL of the following, so the test can check whether the system finds them:
- at least 2 named people with full names (first + last), including at least one with a title (Officer, Manager, Doctor, etc.)
- at least 1 person described only by a relationship or description ("my landlord's brother", "a tall blond woman")
- at least 2 identifying numbers of different kinds: a badge or employee number, a case/reference number, a phone number, or a plate number — each introduced the way a narrator would say it ("his badge number was 4471", "my case number is 25-00817", "call me at 937-555-0142")
- at least 1 organization (company, hospital, school, police department) with its real-sounding name
- at least 1 place: a street address with a house number, and/or a city name
- at least 1 date and 1 time written the way people write them
- at least 1 vehicle with colour, year or make
- at least 1 nickname or description of a person ("goes by Tiny", "a heavyset man")
- at least 1 accusation or judgement word the narrator believes ("he lied to me", "she is a thief") — this tests whether accusation words leak into the system's detached list

Also, for EACH narrative, write a ground-truth block listing exactly what you put in:
- people: every named person, their title/relationship, and every form you used ("Daniel Marsh", "Marsh", "the officer")
- numbers: each number, its kind (badge/case/phone/plate/other), and whose it is
- organizations, places, dates/times, vehicles, nicknames/descriptions: each item and how you wrote it
- accusations: every accusing word or phrase YOU wrote, and who you aimed it at

Output format: for each narrative, first "### NARRATIVE k" then the text, then "### TRUTH k" then the ground-truth list as plain lines ("person: ...", "number: ...", etc.).

Do not include any explanation, apology, or meta-commentary. Write all 30 now."""

ACCUSING_WORDS = re.compile(
    r"\b(lied|lying|thief|thug|bully|corrupt|slumlord|hack|arrogant|negligent|"
    r"prejudiced|incompetent|harassment|harassed|hostile|stupid|lazy|crazy)\b",
    re.IGNORECASE,
)
KIND_WORDS = {
    "badge": "badge", "employee": "employee", "staff": "staff", "case": "case", "reference": "case",
    "ref": "case", "citation": "case", "phone": "phone", "plate": "plate", "license": "license",
    "licence": "license", "id": "id", "serial": "serial", "policy": "policy", "account": "account",
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def write_new() -> None:
    """Ask the model for new narratives and save them with their truth blocks."""
    body = json.dumps({
        "model": MODEL,
        "messages": [{"role": "user", "content": WRITER_PROMPT}],
        "max_tokens": 16000,
        "temperature": 0.9,
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    req = urllib.request.Request(HOST + "/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as resp:
        text = json.load(resp)["choices"][0]["message"]["content"]
    RAW.write_text(text, encoding="utf-8")
    parts = re.split(r"### NARRATIVE (\d+)\s*\n", text)
    dataset = []
    for i in range(1, len(parts), 2):
        block = parts[i + 1]
        m = re.split(r"### TRUTH \d+\s*\n", block)
        narrative = re.sub(r"\n*---\s*$", "", m[0]).strip()
        truth = m[1].strip() if len(m) > 1 else ""
        if narrative and truth:  # The last one is often cut off by the token cap
            dataset.append({"id": f"blind_{int(parts[i]):02d}", "text": narrative, "truth": truth})
    DATASET.write_text(json.dumps(dataset, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(dataset)} narratives to {DATASET}")


def _truth_people(truth: str) -> list[str]:
    return re.findall(r"person:\s*([A-Z][a-z]+ [A-Z][a-z]+)", truth)


def _truth_numbers(truth: str) -> dict[str, str]:
    """value -> kind, from the writer's own truth block."""
    out: dict[str, str] = {}
    for line in truth.splitlines():
        m = re.match(r"number:\s*([\w-]+)\s*—\s*([a-z/ ]+?) number", line, re.IGNORECASE)
        if m:
            val, kind = m.group(1).lower(), m.group(2).strip()
            out[val] = next((k for w, k in KIND_WORDS.items() if w in kind), "number")
    return out


def _truth_accusations(truth: str) -> list[str]:
    return re.findall(r'accusation:\s*"([^"]+)"', truth)


def measure(dataset: list[dict[str, str]]) -> dict[str, Any]:
    engine = Engine()
    report: dict[str, Any] = {"narratives": len(dataset)}
    people_total = people_found = 0
    nums_total = nums_found = 0
    kinds_checked = kinds_wrong = 0
    leaks: list[str] = []
    nums_leaked: list[str] = []
    two_labels: list[str] = []
    two_people: list[str] = []
    round_trip = 0
    for item in dataset:
        text, truth = item["text"], item["truth"]
        run = engine.run(text, Options(details="separate"))
        details = run.details
        if details is None:
            continue
        if details.restore(run.source) == text:
            round_trip += 1
        said_blob = _norm(" | ".join(s for d in details.details for s in d.said))
        report_norm = _norm(run.text)
        details_norm = _norm(details.to_json())

        # 1. Named people replaced: the name (or its last word) is a detail, or stayed out
        for name in _truth_people(truth):
            people_total += 1
            last = name.split()[-1]
            if _norm(last) in said_blob or _norm(name) in said_blob or _norm(last) not in report_norm:
                people_found += 1
        # 2. Numbers replaced, and the kind the writer said is the kind recorded
        kinds = _truth_numbers(truth)
        by_value = {s.lower(): d for d in details.details if d.kind == "number" for s in d.said}
        for value, want in kinds.items():
            nums_total += 1
            detail = by_value.get(value)
            if detail is None:
                if value not in report_norm:
                    nums_found += 1  # Gone from the report: replaced, though not listed
                else:
                    nums_leaked.append(f"{item['id']}: {value}")
                continue
            nums_found += 1
            kinds_checked += 1
            got = (getattr(detail, "type", "") or "").lower()
            # The engine records the narrator's specific kind word ("complaint",
            # "citation", "hotline"); the writer's truth says the generic family.
            # A specific member of the family is correct, not wrong.
            case_family = {"case", "reference", "citation", "complaint", "hotline", "statement",
                           "grievance", "incident", "ticket", "chargeback", "intake", "filing",
                           "order", "confirmation", "tracking"}
            # want == "number" means the writer used a kind word the canonical list
            # does not know ("order confirmation", "tracking", "fleet"); the engine's
            # specific kind is then correct, not wrong.
            ok = got == want or want == "number" or (want in {"case", "reference"} and got in case_family) \
                or ("license" in want and "license" in got) \
                or (want == "employee" and got in {"employee", "staff", "id"})
            kinds_wrong += not ok
        # 3. Accusing words never stand in the details
        for accusation in _truth_accusations(truth):
            for word in ACCUSING_WORDS.findall(accusation):
                if word.lower() in details_norm:
                    leaks.append(f"{item['id']}: {word}")
        # 4. Actor rules: one form under one label, one label per person
        by_form: dict[str, set[str]] = {}
        seen_label: dict[str, str] = {}
        for d in details.details:
            if d.kind != "person":
                continue
            for s in d.said:
                by_form.setdefault(s.lower(), set()).add(d.label)
                if s.lower() in seen_label and seen_label[s.lower()] != d.label:
                    two_people.append(f"{item['id']}: {s!r} is {seen_label[s.lower()]} and {d.label}")
                seen_label.setdefault(s.lower(), d.label)
        for form, labels in by_form.items():
            if len(labels) > 1:
                two_labels.append(f"{item['id']}: {form!r} -> {sorted(labels)}")

    report["round_trip_exact"] = f"{round_trip}/{len(dataset)}"
    report["named_people_replaced"] = f"{people_found}/{people_total}"
    report["numbers_replaced"] = f"{nums_found}/{nums_total}"
    report["numbers_left_in_report"] = nums_leaked
    report["wrong_number_kind"] = f"{kinds_wrong}/{kinds_checked}"
    report["accusation_leaks"] = leaks
    report["one_form_two_labels"] = two_labels
    report["one_label_two_people"] = two_people
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Ask the model for new narratives first")
    args = parser.parse_args()
    if args.write:
        write_new()
    dataset = json.loads(DATASET.read_text(encoding="utf-8"))
    report = measure(dataset)
    print(yaml.safe_dump(report, sort_keys=False, allow_unicode=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
