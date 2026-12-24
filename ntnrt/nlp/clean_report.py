"""
The clean report: no names, badge numbers or other identifiers.

See docs/SCOPE_AND_ETHICS.md, section 6. The caller asks for it with
``TransformRequest(clean_report=True)``.

    Officer Greg Hanson, badge number 4821, grabbed me.
    -> Officer 1, badge number [removed], grabbed me.

Identifiers are taken out before the first pass, so they cannot reach any part
of the result: not the report, the JSON, the trace or the logs. The analysis
still needs to see that "Officer 1" is a person, so it works on stand-in names.
``finish`` then turns those into labels everywhere in the result.

Detection is automatic and can miss a name. Every clean report says so.
"""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from ntnrt.ir.enums import DiagnosticLevel
from ntnrt.ir.schema_v0_1 import Diagnostic
from ntnrt.nlp.language import blank, find_foreign
from ntnrt.nlp.proper_names import (
    FIRST_NAMES,
    MONTHS,
    SURNAMES,
    Verdict,
    is_english,
    is_place_name,
    judge,
    may_be_a_name,
    starts_sentence,
    uses_many_capitals,
)
from ntnrt.nlp.referents import FEMALE_FIRST_NAMES, MALE_FIRST_NAMES
from ntnrt.nlp.relations import LOWER, RELATIONS, UPPER, find_relations
from ntnrt.nlp.spacy_loader import get_nlp

if TYPE_CHECKING:
    from spacy.tokens import Doc

    from ntnrt.ir.schema_v0_1 import TransformResult

REMOVED = "[removed]"
NOTICE = (
    "CLEAN REPORT: names, badge numbers and other identifiers were replaced.\n"
    "This is automatic and can miss some. Check the report before you share it."
)

# =============================================================================
# Names
# =============================================================================

# Titles that say what someone does stay in the label: "Officer 1"
_ROLE_TITLES = {
    "officer": "Officer", "deputy": "Deputy", "sergeant": "Sergeant", "sgt": "Sergeant",
    "detective": "Detective", "lieutenant": "Lieutenant", "lt": "Lieutenant",
    "captain": "Captain", "chief": "Chief", "sheriff": "Sheriff", "trooper": "Trooper",
    "constable": "Constable", "inspector": "Inspector", "agent": "Agent",
    "doctor": "Doctor", "dr": "Doctor", "nurse": "Nurse", "judge": "Judge",
    "professor": "Professor", "principal": "Principal", "attorney": "Attorney", "coach": "Coach",
    "corporal": "Corporal", "cpl": "Corporal", "superintendent": "Superintendent", "director": "Director",
    "practitioner": "Practitioner", "rn": "Nurse", "reverend": "Reverend",
}
_PLURAL_TITLES = {f"{t}s": label for t, label in _ROLE_TITLES.items()} | {"deputies": "Deputy"}
_POLITE_TITLES = {"mr", "mrs", "ms", "miss", "mx", "sir", "madam"}
_MALE, _FEMALE = {"mr", "sir"}, {"mrs", "ms", "miss", "madam"}

_WORD = (
    rf"(?:[{UPPER}]\.|[{UPPER}](?:['’](?=[{UPPER}]))?[{UPPER}{LOWER}]+(?:[-'’](?!s\b)[{UPPER}{LOWER}]+)*)"
)
_AFTER_RELATION = re.compile(rf"(?P<theirs>\b(?:his|her|their) |['’]s )?\b(?:{RELATIONS}),?[ ](?:(?:named|called)[ ])?$")
_NAME = rf"{_WORD}(?:[ ](?:(?:de|da|del|van|von|bin|al|la)[ ])*{_WORD})*"
_CAPITALIZED = re.compile(rf"(?<!\w){_NAME}")  # Not the "B" of "Room 4B."
_NO_CAPITALS = re.compile(r"[\u0590-\u1dff\u2e80-\ud7ff]+")  # Arabic, Chinese and others
_TITLE = r"(?:" + "|".join(
    sorted(_ROLE_TITLES | _PLURAL_TITLES | dict.fromkeys(_POLITE_TITLES), key=len, reverse=True)
) + r")"
_TITLED = re.compile(
    rf"\b(?P<title>(?i:{_TITLE}))\b\.?[ ](?P<names>{_NAME}(?:(?:,[ ]|,?[ ]and[ ])(?!(?i:{_TITLE})\b){_NAME})*)"
)
_NUMBERED_OFFICER = re.compile(r"\b(?P<title>[Oo]fficer|[Dd]eputy|[Tt]rooper)[ ]#?(?P<names>\d{3,8})\b")
_INTRODUCED = re.compile(rf"\b(?:named|name (?:is|was)|(?:is|was) called|goes by|known as)[ ](?P<names>{_NAME})")
_NARRATOR = re.compile(
    rf"\b(?:(?:[Mm]y name(?: is|['’]s)[ ]|I,[ ])(?P<names>{_NAME})"
    rf"|I(?:['’]m| am)[ ](?:(?P<title>(?i:{_TITLE}))\b\.?[ ])?(?P<full>{_WORD}[ ]{_WORD}))"
)

# A capitalized phrase with one of these is a place or an organization
_NOT_A_PERSON = {
    "street", "st", "road", "rd", "avenue", "ave", "boulevard", "blvd", "drive", "lane", "ln",
    "highway", "square", "route", "park", "bridge", "station", "hospital", "clinic", "center",
    "centre", "cafe", "café", "restaurant", "bar", "store", "shop", "market", "mall", "school",
    "college", "university", "church", "court", "house", "hall", "hotel", "department", "division",
    "office", "police", "county", "city", "town", "bank", "company", "inc", "llc", "corp", "ltd",
    "foundation", "union", "association", "agency", "bureau", "services", "service", "printing",
    "apartments", "building", "tower", "library", "airport", "prison", "jail", "internal",
    "affairs", "rights", "act", "disorder", "north", "south", "east", "west", "river", "lake",
}
_NEVER_A_NAME = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january",
    "february", "march", "july", "september", "october",
    "november", "december", "christmas", "thanksgiving", "easter", "english", "spanish", "french",
    "black", "white", "hispanic", "asian", "american", "god", "jesus", "i", "reporter", "ptsd",
    "the", "a", "an", "my", "his", "her", "their", "our", "he", "she", "they", "it", "we", "you",
    "then", "when", "and", "but", "on", "in", "at", "after", "before", "because",
} | set(_ROLE_TITLES) | set(_PLURAL_TITLES) | _POLITE_TITLES
# Stand-ins for the analysis: common as names, no other meaning. A first name can be
# the only sign of who "she" is, so a woman's name gets a woman's name.
_MALE_FIRST = ["Douglas", "Keith", "Walter", "Raymond", "Philip", "Roger", "Timothy", "Gregory", "Kenneth", "Larry"]
_FEMALE_FIRST = ["Judith", "Gloria", "Irene", "Martha", "Janet", "Heather", "Monica", "Caroline", "Teresa", "Brenda"]
_FIRST = ["Alex", "Jamie", "Morgan", "Taylor", "Jordan", "Casey", "Riley", "Avery", "Quinn", "Robin"]
_LAST = [
    "Bennett", "Jennings", "Sutton", "Lawson", "Garrett", "Thornton", "Fletcher", "Whitfield",
    "Osborne", "Holloway", "Merritt", "Vaughn", "Prescott", "Dalton", "Norwood", "Iverson",
    "Radcliffe", "Underwood", "Keller", "Easton", "Hawkins", "Donovan", "Mercer", "Bradshaw",
]


@dataclass
class _Person:
    words: set[str] = field(default_factory=set)
    title: str | None = None
    polite: str | None = None
    is_narrator: bool = False
    is_relative: bool = False        # "my wife, Anna Smith"
    is_their_relative: bool = False  # "his wife, Anna Smith"
    first: str = ""   # stand-ins
    last: str = ""
    label: str = ""


@dataclass(frozen=True)
class _Mention:
    start: int
    end: int
    title: str | None = None
    is_narrator: bool = False


class StandInLeftError(Exception):
    """A name used only for the analysis would have reached the reader."""


@dataclass
class CleanText:
    """A narrative without identifiers, and how to label what replaced them."""

    text: str                                # What the pipeline works on
    labelled: str                            # The same narrative as a reader sees it
    unsure: list[str]                        # Words that stayed, but could be names
    left_out: int                            # Sentences in another language
    _label: Callable[[str], str]

    def finish(self, result: TransformResult) -> TransformResult:
        """Turn stand-ins into labels in every part of the result."""
        finished = _relabel(result, self._label, self.text)
        finished.cleaned_input = self.labelled
        notice = NOTICE
        if self.unsure:
            notice += f"\nThese words were kept, but could be names: {', '.join(self.unsure)}."
        if self.left_out:
            notice += f"\nSentences in another language were left out, because names in them could be missed: {self.left_out}."
        finished.diagnostics.append(Diagnostic(
            id="clean_report", level=DiagnosticLevel.INFO, code="CLEAN_REPORT",
            message=notice.replace("\n", " "), source="clean_report",
        ))
        if finished.rendered_text:
            finished.rendered_text = f"{notice}\n\n{finished.rendered_text}"
        return finished


def clean_text(text: str) -> CleanText:
    """Take every identifier out of ``text``."""
    text = unicodedata.normalize("NFC", text)  # "é" as one letter
    foreign = find_foreign(text)
    text = blank(text, foreign)
    text = re.sub(r"\b([Oo]fficer|[Dd]eputy|[Tt]rooper) #(?=\d)", r"\1 ", text)
    text, numbers = _replace_numbers(text)
    doc = get_nlp()(text)
    mentions, unsure = _find_names(doc)
    people = _group(text, mentions)
    _assign(people, text)

    owners: dict[str, list[_Person]] = {}
    for person in people:
        for word in person.words:
            owners.setdefault(word, []).append(person)

    spans = _all_mentions(doc, mentions, owners, unsure)
    out, position = [], 0
    for start, end in spans:
        words = _words(text[start:end])
        candidates = [p for p in owners[words[-1]] if set(words) <= p.words] or owners[words[-1]]
        # "Marsh" with two Marshes: say so rather than choose one
        narrowed = _narrow(candidates, _title_before(text, start))
        out += [text[position:start], _stand_in(narrowed, words)]
        position = end
    out.append(text[position:])
    stand_in = "".join(out)

    label = _labeller(people, numbers)
    labelled = label(stand_in)
    leftover = [n for p in people for n in (p.first, p.last) if n.lower() in labelled.lower()]
    if leftover or any(n in labelled for n in numbers):
        raise StandInLeftError
    kept = [w for w in dict.fromkeys(unsure) if re.search(rf"\b{re.escape(w)}\b", labelled)]
    return CleanText(text=stand_in, labelled=labelled, unsure=kept, left_out=len(foreign), _label=label)


def _words(name: str) -> list[str]:
    """The words of a name, in their usual spelling: "marcus" and "Marcus" are one name."""
    words = re.findall(r"[^\W\d_][\w'’-]*|\d+", re.sub(r"['’]s\b", "", name))
    if name.islower():
        return [w.capitalize() for w in words]
    words = [re.sub(r"[^\W\d_]+", lambda m: m.group().capitalize(), w) if w.isupper() and len(w) > 2 else w for w in words]
    return [w for w in words if w[0].isupper() or w.isdigit()]


def _find_names(doc: Doc) -> tuple[list[_Mention], list[str]]:
    """Every name, and the words that stay although they could be one."""
    text = doc.text
    found: list[_Mention] = []

    def add(start: int, end: int, title: str | None = None, *, narrator: bool = False) -> None:
        word = re.match(r"\w*", text[end:])
        end += len(word.group()) if word else 0  # "René", never "Ren"
        trimmed = _trim(text, start, end, titled=title is not None, alone=uses_many_capitals(doc))
        if trimmed and not any(m.start < trimmed[1] and trimmed[0] < m.end for m in found):
            found.append(_Mention(*trimmed, title, narrator))

    for match in _NARRATOR.finditer(text):
        add(*match.span("names" if match["names"] else "full"), narrator=True)
    for pattern in (_TITLED, _NUMBERED_OFFICER):
        for match in pattern.finditer(text):
            title = match["title"].lower()
            title = {k: v.lower() for k, v in _PLURAL_TITLES.items()}.get(title, title)
            start = match.start("names")
            for name in re.finditer(rf"{_NAME}|\d+", match["names"]):
                for part in _name_parts(doc, start + name.start(), start + name.end(), titled=True):
                    add(*part, title)
                if match["title"].lower() not in _PLURAL_TITLES:
                    break  # In "Officer Hanson and Jamal Price", Jamal is no officer
    for relation in find_relations(text):
        add(relation.start, relation.end)
    for match in _INTRODUCED.finditer(text):
        add(*match.span("names"))
    unsure: list[str] = []
    for part in (p for match in _CAPITALIZED.finditer(text) for p in _name_parts(doc, *match.span())):
        span = _without_ordinary_start(text, *part)
        trimmed = _trim(text, *span, alone=uses_many_capitals(doc))
        if trimmed is None or any(m.start < trimmed[1] and trimmed[0] < m.end for m in found):
            continue
        verdict = judge(doc, *trimmed)
        if verdict is Verdict.PERSON:
            found.append(_Mention(*trimmed))
        elif verdict is Verdict.UNSURE:
            unsure.append(text[slice(*trimmed)])

    unsure += _NO_CAPITALS.findall(text)
    # "marcus johnson hit me": written without capitals
    for token in doc:
        if token.text.islower() and token.lower_ in MALE_FIRST_NAMES | FEMALE_FIRST_NAMES and is_english(token.lower_) and token.pos_ == "PROPN":
            unsure.append(token.text)
        if not token.text.islower() or token.lower_ not in FIRST_NAMES or len(token.text) < 3 or is_english(token.lower_):
            continue
        end = token.idx + len(token.text)
        following = doc[token.i + 1] if token.i + 1 < len(doc) else None
        if (
            following is not None and following.is_alpha and following.text.islower()
            and (not is_english(following.lower_) or (following.pos_ == "PROPN" and following.lower_ in SURNAMES))
        ):
            end = following.idx + len(following.text)
        add(token.idx, end)
    if not uses_many_capitals(doc):
        found = _widen(text, found)
    return sorted(found, key=lambda m: m.start), unsure


def _name_parts(doc: Doc, start: int, end: int, *, titled: bool = False) -> Iterator[tuple[int, int]]:
    """The whole phrase; only the names in it where Every Word Has A Capital."""
    if not uses_many_capitals(doc):
        yield start, end
        return
    part: list[re.Match[str]] = []
    for word in [*re.compile(r"\S+").finditer(doc.text, start, end), None]:
        lower = word.group().lower() if word else ""
        if word and (lower in FIRST_NAMES or not is_english(lower) or ((part or titled) and lower in SURNAMES)):
            part.append(word)
        elif part:
            yield part[0].start(), part[-1].end()
            part = []
            if titled:
                return
        elif titled:
            return  # "The Officer Stopped My Car"


def _without_ordinary_start(text: str, start: int, end: int) -> tuple[int, int]:
    """"Was Ingrid there?", "Later Abernathy said": the capital only starts the sentence."""
    first, _, rest = text[start:end].partition(" ")
    if rest and re.fullmatch(rf"my|his|her|our|their|the|{RELATIONS}", first, re.IGNORECASE):
        return _without_ordinary_start(text, start + len(first) + 1, end)  # "My Friend Ingrid"
    word = first.lower()
    if not rest or not starts_sentence(text, start) or not is_english(word) or may_be_a_name(text, start):
        return start, end
    # "Rose Martin" and "Will Smith", but not "Will Ingrid come?"
    asks = word in {"will", "may"} and rest.split()[0].lower() in FIRST_NAMES
    if word in FIRST_NAMES and not asks:
        return start, end
    others = [w.lower() for w in rest.split()]
    if all(is_english(w) and w not in FIRST_NAMES and w not in SURNAMES for w in others):
        return start, end  # "Surgical Issues", a heading
    return start + len(first) + 1, end


def _widen(text: str, found: list[_Mention]) -> list[_Mention]:
    """Once "Jamal" is known to be a name, "Jamal Price" is one too."""
    known = {w for m in found for w in _words(text[m.start : m.end])}
    for match in _CAPITALIZED.finditer(text):
        titled = _title_before(text, match.start()) is not None
        span = _trim(text, *_without_ordinary_start(text, *match.span()), titled=titled)
        if not span or " " not in text[slice(*span)] or not known & set(_words(text[slice(*span)])):
            continue
        inside = [m for m in found if span[0] <= m.start and m.end <= span[1]]
        across = any(m.start < span[1] and span[0] < m.end for m in found if m not in inside)
        if across or (len(inside) == 1 and (inside[0].start, inside[0].end) == span):
            continue
        found = [m for m in found if m not in inside]
        found.append(_Mention(
            *span, next((m.title for m in inside if m.title), None),
            any(m.is_narrator for m in inside),
        ))
    return found


def _trim(
    text: str, start: int, end: int, *, titled: bool = False, alone: bool = False
) -> tuple[int, int] | None:
    """The part of ``text[start:end]`` that is a person's name, if any."""
    # Read the whole capitalized phrase: "Mary" in "St. Mary's Hospital" is no person
    after = re.match(rf"(?:['’]s)?(?:[ ]{_WORD})*", text[end:])
    phrase = (text[start:end] + (after.group() if after else "")).lower()
    if alone:  # Where Every Word Has A Capital, the next ones say nothing
        phrase = text[start:end].lower() if " " in text[start:end] else ""
    elif titled and " " not in text[start:end]:
        phrase = after.group().lower() if after else ""  # "Officer Park" is no park
    if _NOT_A_PERSON & set(re.findall(r"\w+", phrase)):
        return None
    if re.search(r"\bSt\.? $", text[:start]):
        return None
    # "marcus johnson" in a text without capitals
    lower_names = set(text[start:end].split()) if text[start:end].islower() else set()
    words = [
        m for m in re.finditer(r"[^\W\d_][\w'’-]*\.?|\d+", text[start:end])
        if m.group()[0].isupper() or m.group().isdigit() or m.group() in lower_names
    ]
    while words and words[0].group().lower().rstrip(".") in _NEVER_A_NAME:
        words.pop(0)
    while words and words[-1].group().lower().rstrip(".") in _NEVER_A_NAME:
        words.pop()
    if not words:
        return None
    first, last = words[0], words[-1]
    end_of_last = re.sub(r"['’]s$", "", last.group()).rstrip(".")
    return start + first.start(), start + last.start() + len(end_of_last)


def _group(text: str, mentions: list[_Mention]) -> list[_Person]:
    """One person per name: "Officer Hanson" is "Greg Hanson" if no other Hanson is named."""
    people: list[_Person] = []
    by_length = sorted(mentions, key=lambda m: -len(_words(text[m.start : m.end])))
    for mention in by_length:
        words = set(_words(text[mention.start : mention.end]))
        if not words:
            continue
        polite = mention.title if mention.title in _POLITE_TITLES else None
        relation = _AFTER_RELATION.search(text[: mention.start])
        same = [
            p for p in people
            if words <= p.words and not _differ(p.polite, polite) and not _shares_surname(p, mention, words)
        ]
        if len(words) == 1 and len(same) > 1:
            continue  # Could be either of them
        person = same[0] if same else _Person(words=words)
        if not same:
            people.append(person)
        if mention.title in _ROLE_TITLES and not person.title:
            person.title = _ROLE_TITLES[mention.title]
        person.polite = person.polite or polite
        person.is_narrator |= mention.is_narrator
        person.is_relative |= relation is not None
        person.is_their_relative |= relation is not None and bool(relation["theirs"])

    def first_mention(person: _Person) -> int:
        return min(m.start for m in mentions if set(_words(text[m.start : m.end])) <= person.words)

    return sorted(people, key=first_mention)


def _shares_surname(person: _Person, mention: _Mention, words: set[str]) -> bool:
    """"Agent Smith" is not "his wife, Anna Smith", and "Mrs. Hale" is not "Trooper Hale"."""
    if len(words) < len(person.words):
        if mention.title in _ROLE_TITLES:
            return person.is_relative
        return mention.title in _POLITE_TITLES and person.is_their_relative
    if len(words) > 1:
        return False
    return bool(
        (person.title and not person.polite and mention.title in _POLITE_TITLES)
        or (person.polite and not person.title and mention.title in _ROLE_TITLES)
    )


def _differ(a: str | None, b: str | None) -> bool:
    """Mr. Webb and Mrs. Webb are two people."""
    return (a in _MALE and b in _FEMALE) or (a in _FEMALE and b in _MALE)


def _assign(people: list[_Person], text: str) -> None:
    def unused(names: list[str]) -> Iterator[str]:
        yield from (n for n in names if not re.search(rf"\b{n}\b", text, re.IGNORECASE))
        for suffix in ("ton", "field", "worth", "ham", "ley"):
            yield from (n + suffix for n in names if n.lower() + suffix not in text.lower())

    firsts, lasts = unused(_FIRST), unused(_LAST)
    male, female = unused(_MALE_FIRST), unused(_FEMALE_FIRST)
    number = 0
    for person in people:
        words = {w.lower() for w in person.words}
        gender = male if words & MALE_FIRST_NAMES else female if words & FEMALE_FIRST_NAMES else firsts
        person.first, person.last = next(gender), next(lasts)
        if person.is_narrator:
            person.label = "Reporter"
        else:
            number += 1
            person.label = f"{person.title or 'Person'} {number}"


def _all_mentions(
    doc: Doc, mentions: list[_Mention], owners: dict[str, list[_Person]], unsure: list[str]
) -> list[tuple[int, int]]:
    """Every place that names someone, also where only the first pass knew the name."""
    text = doc.text
    spans = [(m.start, m.end) for m in mentions]
    known = "|".join(re.escape(w) for w in sorted(owners, key=len, reverse=True))

    def is_kept(start: int, end: int) -> bool:
        """"in May" and "Mark my words" stay, also in a story about May and Mark."""
        word = text[start:end].lower()
        if not (word in MONTHS or is_place_name(word) or is_english(word)) or _title_before(text, start):
            return False
        verdict = judge(doc, start, end)
        if verdict is Verdict.UNSURE and is_place_name(word):
            unsure.append(text[start:end])
            return True
        return verdict is Verdict.OTHER

    if known:
        for match in re.finditer(rf"\b(?:{known})(?:[ ](?:{known}))*\b", text):
            if not is_kept(*match.span()) and not any(s < match.end() and match.start() < e for s, e in spans) and _trim(
                text, *match.span(), titled=_title_before(text, match.start()) is not None
            ):
                spans.append(match.span())
        # "MARCUS!" in a shout
        for match in re.finditer(rf"\b(?:{known.upper()})\b", text):
            if len(match.group()) > 2 and not any(s < match.end() and match.start() < e for s, e in spans):
                word = next(w for w in owners if w.upper() == match.group())
                owners[match.group()] = owners[word]
                spans.append(match.span())
    return sorted(s for s in spans if _words(text[s[0] : s[1]]) and _words(text[s[0] : s[1]])[-1] in owners)


def _title_before(text: str, start: int) -> str | None:
    before = re.search(rf"\b({_TITLE})\.?[ ]$", text[:start], re.IGNORECASE)
    return before.group(1).lower() if before else None


def _narrow(candidates: list[_Person], title: str | None) -> list[_Person]:
    if title in _ROLE_TITLES:
        candidates = [p for p in candidates if p.title == _ROLE_TITLES[title]] or candidates
    elif title:
        candidates = (
            [p for p in candidates if p.polite and not _differ(p.polite, title)]
            or [p for p in candidates if not _differ(p.polite, title)] or candidates
        )
    return candidates


def _stand_in(candidates: list[_Person], words: list[str]) -> str:
    if len(candidates) > 1:
        return " or ".join(p.last for p in candidates)
    person = candidates[0]
    if len(words) > 1:
        return f"{person.first} {person.last}"
    is_first_name = words[0].lower() in MALE_FIRST_NAMES | FEMALE_FIRST_NAMES
    return person.first if is_first_name else person.last


def _labeller(people: list[_Person], numbers: list[str]) -> Callable[[str], str]:
    """A function that turns every stand-in in a text into its label."""
    labels = {n.lower(): p.label for p in people for n in (p.first, p.last)}
    if not labels and not numbers:
        return lambda text: text
    name = "|".join(labels) or r"(?!)"
    title = _TITLE
    names = re.compile(
        rf"(?:\b(?P<title>{title})\.?\s+)?\b(?P<name>{name})(?:\s+(?:{name}))*\b", re.IGNORECASE
    )
    group = re.compile(
        rf"\b(?P<title>{'|'.join(_PLURAL_TITLES)})\s+(?P<names>(?:{name})(?:\s+(?:{name}))*"
        rf"(?:(?:,\s+|,?\s+(?:and|or)\s+)(?:{name})(?:\s+(?:{name}))*)*)\b", re.IGNORECASE
    )
    removed = re.compile("|".join(re.escape(n) for n in numbers) or r"(?!)", re.IGNORECASE)

    def one(match: re.Match[str]) -> str:
        label = labels[match["name"].lower()]
        said = (match["title"] or "").lower()
        if said in _ROLE_TITLES and label != "Reporter":
            return f"{_ROLE_TITLES[said]} {label.split()[-1]}"
        return label

    def several(match: re.Match[str]) -> str:
        only_numbers = re.sub(
            rf"(?:{name})(?:\s+(?:{name}))*",
            lambda m: labels[m.group().split()[0].lower()].split()[-1],
            match["names"], flags=re.IGNORECASE,
        )
        return f"{match['title']} {only_numbers}"

    return lambda text: removed.sub(REMOVED, names.sub(one, group.sub(several, text)))


# =============================================================================
# Numbers
# =============================================================================

_KINDS = (
    r"badge|employee|staff|student|case|file|complaint|report|incident|license|licence|passport|"
    r"account|policy|social security|registration|plate|license plate|licence plate|medical record|"
    r"driver['’]s license|serial|unit|warrant|claim|id"
)
_NUMBERS = [
    re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    re.compile(r"(?:https?://|www\.)\S+[\w/]"),
    re.compile(r"(?<![\w-])(?:\+?\d{1,2}[ .-]?)?(?:\(\d{3}\)|\d{3})[ .-]?\d{3}[ .-]\d{4}\b"),
    re.compile(r"(?<![\w-])(?:\+|0)\d(?:[ .-]?\d){7,13}\b"),
    re.compile(r"\b(?i:extension|ext\.?)[ ](?P<value>\d{2,6})\b"),
    re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    re.compile(
        r"\b(?i:plate|registration)(?:[ ](?i:number|no\.?))?(?:[ ](?i:is|was)|:)?[ ]"
        r"(?P<value>(?=[A-Z -]*\d)[A-Z0-9]{1,4}[ -]?[A-Z0-9]{2,5})\b"
    ),
    re.compile(
        rf"\b(?i:{_KINDS})(?:[ ](?i:number|no\.?|id|code))?(?:[ ](?i:is|was)|:)?[ ]?#?[ ]?"
        r"(?P<value>(?=[A-Z-]*\d)[A-Z0-9][A-Z0-9-]{2,}(?:[ ]\d{2,4}[A-Z]?)?)\b"
    ),
    re.compile(r"\b(?i:number|no\.)[ ]#?(?P<value>\d{5,})\b"),
    re.compile(r"\b(?i:date of birth|dob|born on)(?:[ ](?i:is|was)|:)?[ ](?P<value>[\d/-]{6,10}|[A-Z][a-z]+ \d{1,2}(?:, \d{4})?)"),
    re.compile(
        r"\b(?P<value>\d{1,5}[A-Za-z]?)[ ](?=(?:[A-Z][a-z]+[ ]){1,3}"
        r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Lane|Ln|Court|Place|Way)\b)"
    ),
    re.compile(r"\b(?i:apartment|apt\.?|flat)[ ]#?(?P<value>\d+[A-Za-z]?|[A-Z]\d*)\b"),
]


def _replace_numbers(text: str) -> tuple[str, list[str]]:
    """Put a stand-in number in place of every identifying one."""
    stand_ins: list[str] = []
    candidate = 90001

    def replace(match: re.Match[str]) -> str:
        nonlocal candidate
        start, end = match.span("value") if "value" in match.re.groupindex else match.span()
        if text_so_far[start:end] in stand_ins:
            return match.group()
        while str(candidate) in text_so_far:
            candidate += 1
        stand_in = str(candidate)
        candidate += 1
        stand_ins.append(stand_in)
        whole = match.group()
        return whole[: start - match.start()] + stand_in + whole[end - match.start() :]

    text_so_far = text
    for pattern in _NUMBERS:
        text_so_far = pattern.sub(replace, text_so_far)
    return text_so_far, stand_ins


# =============================================================================
# The result
# =============================================================================

def _relabel(result: TransformResult, label: Callable[[str], str], text: str) -> TransformResult:
    segments = {s.id: s.text for s in result.segments}

    def moved(source: str, offset: int) -> int:
        return len(label(source[:offset]))

    def visit(value: Any, source: str) -> Any:
        if isinstance(value, Enum):
            return value
        if isinstance(value, str):
            return label(value)
        if isinstance(value, dict):
            return {visit(k, source): visit(v, source) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return type(value)(visit(v, source) for v in value)
        if isinstance(value, BaseModel):
            names = list(type(value).model_fields)
        elif dataclasses.is_dataclass(value) and not isinstance(value, type):
            names = [f.name for f in dataclasses.fields(value)]
        else:
            return value

        own = getattr(value, "segment_id", None) or getattr(value, "source_segment_id", None)
        positions = segments.get(own, source) if isinstance(own, str) else source
        changes = {}
        for name in names:
            old = getattr(value, name)
            if name in {"start_char", "end_char", "start_offset", "end_offset"} and isinstance(old, int):
                changes[name] = moved(positions, old)
            else:
                # What a segment contains is counted from the start of that segment
                inner = segments.get(getattr(value, "id", ""), positions)
                changes[name] = visit(old, inner)
        if isinstance(value, BaseModel):
            return value.model_copy(update=changes)
        return dataclasses.replace(value, **changes)

    cleaned: TransformResult = visit(result, text)
    return cleaned
