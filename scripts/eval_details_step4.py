"""
Step 4 of the details milestone: measure on text the rules were not written for.

The writer is a language model that has never seen NTNRT's code, rules or test
data. It writes first-person complaints and, for each one, a ground-truth block
saying what it put in. This script runs the Engine over those narratives with
every kind of detail separate, and scores the report against the writer's own
truth block. The goals are in docs/milestones/details_milestone.md §9.

    python scripts/eval_details_step4.py                      # score the first set
    python scripts/eval_details_step4.py --set second --write  # ask the model for a new set, and score it
    python scripts/eval_details_step4.py --set third --time    # only the time per report

A set is a pair of files in data/eval/step4: the narratives and their truth
blocks, exactly as the writer produced them. Never edit one by hand, and never
overwrite one: once the rules were changed because of a set, it is no longer new,
and only a further set can say how good the rules are on new text.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

import yaml

from factualreport import Engine, Options
from ntnrt.nlp.clean_report import KINDS

REPO = Path(__file__).resolve().parents[1]
SETS = REPO / "data" / "eval" / "step4"
FIRST_SET = "blind_narratives"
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


def write_new(dataset_file: Path) -> None:
    """Ask the model for new narratives and save them with their truth blocks."""
    if dataset_file.exists():
        raise SystemExit(f"{dataset_file.name} exists. Choose another name with --set.")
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
    dataset_file.with_name(f"{dataset_file.stem}_raw.md").write_text(text, encoding="utf-8")
    parts = re.split(r"### NARRATIVE (\d+)\s*\n", text)
    dataset = []
    for i in range(1, len(parts), 2):
        block = parts[i + 1]
        m = re.split(r"### TRUTH \d+\s*\n", block)
        narrative = re.sub(r"\n*---\s*$", "", m[0]).strip()
        truth = m[1].strip() if len(m) > 1 else ""
        if narrative and truth:  # The last one is often cut off by the token cap
            dataset.append({"id": f"blind_{int(parts[i]):02d}", "text": narrative, "truth": truth})
    dataset_file.write_text(json.dumps(dataset, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(dataset)} narratives to {dataset_file}")


def read_set(dataset_file: Path) -> list[dict[str, str]]:
    """
    The narratives of a set, each once.

    A writer can stop ("Let me redo this") and write a narrative again. Its last version counts.
    """
    last: dict[str, dict[str, str]] = {}
    for item in json.loads(dataset_file.read_text(encoding="utf-8")):
        last[item["id"]] = {**item, "truth": re.sub(r"(?m)^[-*•][ ]+", "", item["truth"])}
    return list(last.values())


def _truth_people(truth: str) -> list[str]:
    """First and last name of everybody who has both: "Dr. Harlan Steep" is Harlan Steep."""
    people = []
    for line in re.findall(r"^person:\s*([^—(;]+)", truth, re.MULTILINE):
        name = re.match(r"(?:[A-Z][a-z]*\. )*([A-Z][\w'’-]+(?: [A-Z][\w'’.-]+)+)", line.strip())
        if name and not re.search(r"['’]s\b", name[1]):  # "Officer Marsh's partner" is not Marsh
            people.append(name[1])
    return people


def _truth_short_names(truth: str, text: str) -> list[str]:
    """Nicknames, and first names of people without a surname: "Spike", "Dolly", "Sheila"."""
    lines = re.findall(r"^(?:person|nickname/description):.*$", truth, re.MULTILINE)
    found = set(re.findall(r"^person:\s*([A-Z][a-z]+) (?:—|\()", truth, re.MULTILINE))
    found |= {w for line in lines for w in re.findall(r"[\"'“‘](?:The )?([A-Z][\w-]+)[\"'”’,]", line)}
    found |= {w for line in lines for w in re.findall(r"\bgoes by ([A-Z][\w-]+)", line)}
    in_a_name = {w for name in _truth_people(truth) for w in name.split()}
    return sorted(w for w in found - in_a_name - {"Manager", "Officer", "Doctor", "She", "He", "My"} if re.search(rf"\b{re.escape(w)}\b", text))


def _truth_items(truth: str) -> dict[str, str]:
    """What the writer listed for each kind of detail, as one text."""
    fields = {
        "person": "person|nickname/description", "organization": "organization", "place": "place",
        "date": "date/time", "vehicle": "vehicle",
    }
    truth = re.sub(r"(?m)^(person:[^—\n]*)—[^;\n]*", r"\1", truth)  # "Chad Wilkins — TradeHaven moderator; ..."
    return {kind: _norm(" | ".join(re.findall(rf"^(?:{names}):\s*(.+)$", truth, re.MULTILINE))) for kind, names in fields.items()}


def _wrong_kind(kind: str, said: list[str], items: dict[str, str]) -> bool:
    """
    The writer listed it, but as something else: a company under "person".

    A library is an organization in a place, so these two are not told apart.
    """
    allowed = {"organization", "place"} if kind in {"organization", "place"} else {kind}
    forms = [re.sub(r"^(?:the|an?) ", "", _norm(s)) for s in said]
    listed = {k for k, text in items.items() if any(re.search(rf"(?<!\w){re.escape(f)}(?!\w)", text) for f in forms)}
    return bool(listed) and not listed & allowed


def _truth_numbers(truth: str) -> dict[str, str]:
    """value -> kind, from the writer's own truth block."""
    out: dict[str, str] = {}
    for line in truth.splitlines():
        # "4471 — badge number — Officer Marsh's", "4471 (badge number, Officer Marsh's)", "4471, badge number, Marsh's"
        m = re.match(r"number:\s*([\w-]*\d[\w-]*)(?:\s*(?:—|\(|,)\s*([^,;)—]+)|\s*$)", line)
        if m and (m[2] or "").strip() != "other":  # "14 — other — number of documented nights" is no identifier
            val, kind = m[1].lower(), (m[2] or "").lower()
            out[val] = next((k for w, k in KIND_WORDS.items() if re.search(rf"\b{re.escape(w)}\b", kind)), "number")
    return out


def _unread(truth: str) -> list[str]:
    """
    Lines about numbers and accusations that say something the functions here do not find.

    Without this, a writer with another layout gives "0 faults" for things nobody checked.
    """
    lines = re.findall(r"^(?:number|accusations?):.*$", truth, re.MULTILINE)
    missing = [f"nothing read about {what}" for what, read in (("people", _truth_people), ("numbers", _truth_numbers)) if not read(truth)]
    return missing + [
        line for line in lines
        if not re.match(r"\w+:\s*(?:none\b.*)?$", line, re.IGNORECASE) and " other " not in line
        and not (_truth_numbers(line) if line.startswith("number") else _truth_accusations(line))
    ]


def _truth_accusations(truth: str) -> list[str]:
    lines = re.findall(r"^accusations?:.*$", truth, re.MULTILINE)
    return [said for line in lines for said in re.findall(r'"([^"]+)"', line)]


def measure(dataset: list[dict[str, str]]) -> dict[str, Any]:
    engine = Engine()
    report: dict[str, Any] = {"narratives": len(dataset)}
    people_total = 0
    names_left: list[str] = []
    short_total = 0
    short_left: list[str] = []
    labels = 0
    details_checked = 0
    details_wrong: list[str] = []
    people_unlisted: list[str] = []
    joined: list[str] = []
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
        report_norm = _norm(run.text)
        details_norm = _norm(details.to_json())

        # 1. Named people replaced: the surname stands nowhere in the report. One place is
        # enough to fail, even if the name was found elsewhere. The list of doubtful
        # words at the top is a warning, so it is told apart
        names = _truth_people(truth)
        warned = re.search(r"These words were kept, but could be names: (.*)", run.text)
        for name in names:
            people_total += 1
            last = re.escape(name.split()[-1])
            if re.search(rf"\b{last}\b", run.text):
                is_listed = warned is not None and re.search(rf"\b{last}\b", warned[1])
                names_left.append(f"{item['id']}: {name} ({'listed as doubtful' if is_listed else 'without a warning'})")
        for name in _truth_short_names(truth, text):
            short_total += 1
            if re.search(rf"\b{re.escape(name)}\b", run.text):
                short_left.append(f"{item['id']}: {name}")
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
                           "order", "confirmation", "tracking", "log", "claim", "report"}
            # want == "number" means the writer used a kind word the canonical list
            # does not know ("order confirmation", "tracking", "fleet"); the engine's
            # specific kind is then correct, not wrong.
            ok = got == want or want == "number" or (want in {"case", "reference"} and got in case_family) \
                or ("license" in want and "license" in got) \
                or (want in {"employee", "staff"} and got in {"employee", "staff", "id"})
            kinds_wrong += not ok
        # 3. Accusing words never stand in the details
        for accusation in _truth_accusations(truth):
            for word in ACCUSING_WORDS.findall(accusation):
                if word.lower() in details_norm:
                    leaks.append(f"{item['id']}: {word}")
        # 4. Actor rules, against the writer's list: no label for two people, no person with two
        labels_of: dict[str, set[str]] = {}
        for d in details.details:
            if d.kind != "person":
                continue
            labels += 1
            who = {n for n in names for s in d.said if n.split()[-1] in re.findall(r"[\w'’-]+", s)}
            longest = set(max(d.said, key=len).split())
            if any(not longest & set(s.split()) for s in d.said):
                joined.append(f"{item['id']}: {d.label} is {list(d.said)}")
            if len(who) > 1:
                two_people.append(f"{item['id']}: {d.label} is {sorted(who)}")
            for name in who:
                labels_of.setdefault(name, set()).add(d.label)
        two_labels += [f"{item['id']}: {n} is {sorted(found)}" for n, found in labels_of.items() if len(found) > 1]
        # 5. The kind of everything else, with every kind separate
        everything = engine.run(text, Options(details=dict.fromkeys(KINDS, "separate"))).details
        items = _truth_items(truth)
        for d in everything.details if everything else []:
            if d.kind not in items or d.label == "Reporter":
                continue
            details_checked += 1
            is_a_person = d.kind != "person" and any(n in s for n in names for s in d.said)
            if is_a_person or _wrong_kind(d.kind, d.said, items):
                details_wrong.append(f"{item['id']}: {d.said[0]} is no {d.kind}")
            elif d.kind == "person" and not any(_norm(s) in items["person"] for s in d.said):
                people_unlisted.append(f"{item['id']}: {d.said[0]}")

    report["lines_of_the_writer_not_read"] = [f"{i['id']}: {line}" for i in dataset for line in _unread(i["truth"])]
    report["round_trip_exact"] = f"{round_trip}/{len(dataset)}"
    report["named_people_replaced"] = f"{people_total - len(names_left)}/{people_total}"
    report["names_left_in_report"] = names_left
    report["nicknames_and_first_names_replaced"] = f"{short_total - len(short_left)}/{short_total}"
    report["nicknames_left_in_report"] = short_left
    report["numbers_replaced"] = f"{nums_found}/{nums_total}"
    report["numbers_left_in_report"] = nums_leaked
    report["wrong_number_kind"] = f"{kinds_wrong}/{kinds_checked}"
    report["accusation_leaks"] = leaks
    report["wrong_kind_of_the_rest"] = f"{len(details_wrong)}/{details_checked}"
    report["wrong_kinds"] = details_wrong
    report["people_the_writer_did_not_list"] = people_unlisted  # To be read: some are no people
    report["labels_for_people"] = labels
    report["names_joined_with_a_nickname"] = joined  # To be read: is it one person each time?
    report["one_label_two_people"] = two_people
    report["one_person_two_labels"] = two_labels
    return report


def measure_time(dataset: list[dict[str, Any]], rounds: int = 3) -> dict[str, Any]:
    """Milliseconds per report, normal and with details in turn. The best round of each story counts."""
    engine = Engine()
    options = {"normal": Options(), "details": Options(details=dict.fromkeys(KINDS, "separate"))}
    for option in options.values():
        engine.run(dataset[0]["text"], option)  # The first report also loads word lists
    best = {name: [float("inf")] * len(dataset) for name in options}
    for _ in range(rounds):
        for i, item in enumerate(dataset):
            for name, option in options.items():
                start = time.perf_counter()
                engine.run(item["text"], option)
                best[name][i] = min(best[name][i], time.perf_counter() - start)
    return {
        "stories": len(dataset),
        "characters_per_story": sum(len(item["text"]) for item in dataset) // len(dataset),
        **{f"ms_{name}": round(sum(times) / len(times) * 1000) for name, times in best.items()},
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set", default=FIRST_SET, help="Name of the set in data/eval/step4")
    parser.add_argument("--write", action="store_true", help="Ask the model for new narratives first")
    parser.add_argument("--time", action="store_true", help="Measure only the time per report")
    args = parser.parse_args()
    dataset_file = SETS / f"{args.set}.json"
    if args.write:
        write_new(dataset_file)
    dataset = read_set(dataset_file)
    report = measure_time(dataset) if args.time else measure(dataset)
    print(yaml.safe_dump(report, sort_keys=False, allow_unicode=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
