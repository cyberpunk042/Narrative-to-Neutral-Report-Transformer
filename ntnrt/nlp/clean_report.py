"""
The clean report: no names, badge numbers or other identifiers.

See docs/SCOPE_AND_ETHICS.md, section 6. The caller asks for it with
``TransformRequest(clean_report=True)``.

    Officer Greg Hanson, badge number 4821, grabbed me.
    -> Officer 1, badge number [Badge 1], grabbed me.

Identifiers are taken out before the first pass, so they cannot reach any part
of the result: not the report, the JSON, the trace or the logs. The analysis
still needs to see that "Officer 1" is a person, so it works on stand-in names.
``finish`` then turns those into labels everywhere in the result.

The caller chooses for each kind of detail: people, numbers, organizations and so on
(see `KINDS`; ntnrt/nlp/things.py finds all but the first two).

With ``keep_details=True`` the caller also gets what was taken out, apart from
the report (see ntnrt/ir/details.py). Without it, nobody does.

Detection is automatic and can miss a name. Every clean report says so.
"""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum
from itertools import count, pairwise, product
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from ntnrt.ir.details import Detail, Mention, SeparatedDetails
from ntnrt.ir.enums import DiagnosticLevel
from ntnrt.ir.schema_v0_1 import Diagnostic
from ntnrt.nlp.language import blank, find_foreign
from ntnrt.nlp.proper_names import (
    COLORS,
    FIRST_NAMES,
    MONTHS,
    SURNAMES,
    Verdict,
    is_company,
    is_english,
    is_place_name,
    judge,
    judge_known,
    judge_like_a_place,
    just_before,
    may_be_a_name,
    starts_sentence,
    uses_many_capitals,
)
from ntnrt.nlp.referents import FEMALE_FIRST_NAMES, MALE_FIRST_NAMES, introduced_as
from ntnrt.nlp.relations import LOWER, RELATIONS, UPPER, find_relations
from ntnrt.nlp.spacy_loader import get_nlp, text_of
from ntnrt.nlp.things import COLOR, MAKE, WHO, Labels, Thing, assign, find_named, find_things

if TYPE_CHECKING:
    from spacy.tokens import Doc

    from ntnrt.ir.schema_v0_1 import Entity, TransformResult

# What can be kept in the report, kept apart or dropped
KINDS = ("person", "number", "organization", "place", "date", "vehicle", "description")
CHOICES = ("inline", "separate", "drop")
NAMES_AND_NUMBERS = {"person": "drop", "number": "drop"}

NOTICE = "This is automatic and can miss some. Check the report before you share it."
_CALLED = {
    "person": ["names"], "number": ["badge numbers", "other identifiers"], "organization": ["organizations"],
    "place": ["places"], "date": ["dates", "times"], "vehicle": ["vehicles"], "description": ["descriptions of people"],
}

# =============================================================================
# Names
# =============================================================================

# Titles that say what someone does stay in the label: "Officer 1"
ROLE_TITLES = {
    "officer": "Officer", "deputy": "Deputy", "sergeant": "Sergeant", "sgt": "Sergeant",
    "detective": "Detective", "lieutenant": "Lieutenant", "lt": "Lieutenant",
    "captain": "Captain", "chief": "Chief", "sheriff": "Sheriff", "trooper": "Trooper",
    "constable": "Constable", "inspector": "Inspector", "agent": "Agent",
    "doctor": "Doctor", "dr": "Doctor", "nurse": "Nurse", "judge": "Judge",
    "professor": "Professor", "principal": "Principal", "attorney": "Attorney", "coach": "Coach",
    "corporal": "Corporal", "cpl": "Corporal", "superintendent": "Superintendent", "director": "Director",
    "practitioner": "Practitioner", "rn": "Nurse", "reverend": "Reverend",
}
PLURAL_TITLES = {f"{t}s": label for t, label in ROLE_TITLES.items()} | {"deputies": "Deputy"}
_POLITE_TITLES = {"mr", "mrs", "ms", "miss", "mx", "sir", "madam"}
_MALE, _FEMALE = {"mr", "sir"}, {"mrs", "ms", "miss", "madam"}

_WORD = (
    rf"(?:[{UPPER}]\.|[{UPPER}](?:['’](?=[{UPPER}]))?[{UPPER}{LOWER}]+(?:[-'’](?!s\b)[{UPPER}{LOWER}]+)*)"
)
_AFTER_RELATION = re.compile(rf"(?P<theirs>\b(?:his|her|their) |['’]s )?\b(?:{RELATIONS}),?[ ](?:(?:named|called)[ ])?$")
_NAME = rf"{_WORD}(?:[ ](?:(?:de|da|del|van|von|bin|al|la)[ ])*{_WORD})*"
_NAME_OR_NUMBER = re.compile(rf"{_NAME}|\d+")
_CAPITALIZED = re.compile(rf"(?<!\w){_NAME}")  # Not the "B" of "Room 4B."
_NO_CAPITALS = re.compile(r"[\u0590-\u1dff\u2e80-\ud7ff]+")  # Arabic, Chinese and others
_TITLE = r"(?:" + "|".join(
    sorted(ROLE_TITLES | PLURAL_TITLES | dict.fromkeys(_POLITE_TITLES), key=len, reverse=True)
) + r")"
# "Dr. Prescott", but "They sent an inspector. Prescott lied" has two sentences
_DOT = r"(?i:" + "|".join(
    rf"(?<=\b{t})\." for t in ("sgt", "sgts", "lt", "lts", "dr", "drs", "cpl", "cpls", "rn", "mr", "mrs", "ms", "mx")
) + r")?"
_TITLED = re.compile(
    rf"\b(?P<title>(?i:{_TITLE}))\b{_DOT}[ ](?P<names>{_NAME}(?:(?:,[ ]|,?[ ]and[ ])(?!(?i:{_TITLE})\b){_NAME})*)"
)
_NUMBERED_OFFICER = re.compile(r"\b(?P<title>[Oo]fficer|[Dd]eputy|[Tt]rooper)[ ]#?(?P<names>\d{3,8})\b")
_INTRODUCED = re.compile(rf"\b(?:named|name (?:is|was)|(?:is|was) called|goes by|known as)[ ](?P<names>{_NAME})")
_NARRATOR = re.compile(
    rf"\b(?:(?:[Mm]y name(?: is|['’]s)[ ]|I,[ ])(?P<names>{_NAME})"
    rf"|I(?:['’]m| am)[ ](?:(?P<title>(?i:{_TITLE}))\b{_DOT}[ ])?(?P<full>{_WORD}[ ]{_WORD}))"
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
    "id", "then", "when", "and", "but", "on", "in", "at", "after", "before", "because",
} | set(ROLE_TITLES) | set(PLURAL_TITLES) | _POLITE_TITLES
# What somebody does, said with a capital: "Manager Felix Grant" is Felix Grant. None of them is a surname
_JOBS = {
    "manager", "supervisor", "receptionist", "cashier", "technician", "coordinator", "assistant", "representative",
    "administrator", "specialist", "instructor", "librarian", "secretary", "dispatcher", "landlord", "landlady",
    "superintendent", "counselor", "counsellor", "therapist", "paramedic", "investigator",
}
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


# "A man they call Big Red"
_NICKNAMED = re.compile(
    rf"\b(?i:(?:they|we|people|everyone|everybody) (?:all )?calls?(?: him| her)?|known as|goes by|went by|nicknamed|alias|a\.?k\.?a\.?|"
    rf"calls? (?:him|her)self)[ ][\"“']?(?P<name>{_NAME})"
)
# In quotation marks: "who everyone in the department calls "Quantum"", "her name tag said "Dolly""
_NOT_BY_PHONE = "".join(rf"(?<!{word} )" for word in ("should", "would", "could", "will", "must", "can", "to", "not"))
_NICKNAMED_IN_QUOTES = re.compile(
    rf"\b(?:[Ww]hom? (?:[\w'’-]+ ){{1,8}}?{_NOT_BY_PHONE}calls?|"
    r"(?i:go|going|known) by(?: the (?:nick)?name(?: of)?)?|"
    r"(?P<tag>(?i:name ?(?:tag|plate|badge)) (?:\w+ )?(?:said|says|read|reads))),?[ ]"
    rf"[\"“'‘](?P<name>{_NAME})(?=[.,]?[\"”'’])"
)
# "A woman with a mullet that neighbors call "Tank"", "a man everyone in the class calls "Bookworm"".
# Only of a person: "a room that guards call "Paradise"" is none
_NICKNAMED_BY_MANY = re.compile(
    rf"\b(?i:{WHO}|{RELATIONS})(?:[ ](?:with|in|wearing)[ ](?:[\w'’-]+[ ]){{0,6}}?[\w'’-]+)?,?[ ]"
    r"(?:(?:that|whom?)[ ](?:[\w'’-]+[ ]){1,5}?" + _NOT_BY_PHONE + r"call|(?:that[ ]|whom?[ ])?(?:everyone|everybody)[ ](?:[\w'’-]+[ ]){0,4}?calls"
    rf"|(?:people|they|we|neighbou?rs|co-?workers|colleagues|tenants|residents|students|kids|locals|friends)[ ](?:[\w'’-]+[ ]){{0,3}}?{_NOT_BY_PHONE}call),?[ ]"
    rf"[\"“'‘](?P<name>{_NAME})(?=[.,]?[\"”'’])"
)
_USER_NAME = re.compile(r"\b(?i:user ?name|screen name|handle),?[ ](?:(?:is|was|of)[ ])?[\"“'‘](?P<name>[A-Z][\w.-]*\w)(?=[.,]?[\"”'’])")
# "A man who goes by Coach": a title, and no name after it
_TITLE_AS_NAME = re.compile(
    rf"\b(?i:goes by|went by|known as|nicknamed|calls? (?:him|her)self|(?:everyone|everybody|people|they) calls? (?:him|her))"
    rf"[ ][\"“'‘]?(?P<name>(?=[A-Z])(?i:{'|'.join(t for t in ROLE_TITLES if len(t) > 3)}))\b(?![ ][{UPPER}])"
)
_NICKNAMES = (_NICKNAMED, _NICKNAMED_IN_QUOTES, _NICKNAMED_BY_MANY, _USER_NAME)
# What says that a nickname and a name are one person. The words from the one to the other, with nobody else in between
_IS = r"(?:is|was|appears to be|seems to be|turned out to be|(?:is|was) (?:listed|given|shown|written)\b[^.\n]{0,50}? as)"
# What can stand after a nickname and is still about it: "because she's always smiling", "(not actually a doctor)"
_WHY = r"(?:[ ][a-z]+(?=[\"”'’]))?[,.]?[\"”'’]?(?:[ ](?:because|since|due to|according to|based on)\b[^.!?;\n—–]*?|[ ]\([^)\n]*\))?"
_REAL_NAME_FOLLOWS = re.compile(
    # "Sparks," whose real name is; "Thunder" according to a name sticker — real name is; Ravi's full name is
    rf"(?:{_WHY}[ ]?[,—–(]?[ ]?(?:(?:and|but|though|although)[ ])?(?:whose|his|her|their|is)?|['’]s)"
    rf"[ ]?(?:real|full|actual|legal) name(?: {_IS})?:?[ ]"
    r"|[,.]?[\"”'’]?[ ]?\(?short for[ ]"  # "Tiny," short for
)
# "Sweet pea" because she's always smiling, named; "Doc" (not actually a doctor), is named
_NAMED_FOLLOWS = re.compile(rf"{_WHY},?[ ](?:and[ ])?(?:is[ ]|was[ ])?named[ ]")
_NEXT_SENTENCE = re.compile(r"[^.!?\n]*[.!?][\"”'’]?[ ](?P<whose>His|Her|Their)(?: (?:real|full|actual|legal))? name(?: is|['’]s| was)[ ]")
_SOMEBODY_ELSE = re.compile(
    rf"\b(?:an?|the|my|his|her|their|another|some|this|that)[ ](?:[\w-]+[ ]){{0,2}}?(?:{RELATIONS}|{WHO})\b", re.IGNORECASE
)
_NICKNAME_FOLLOWS = re.compile(
    r",?[ ]\(?(?:(?:who|and|but)[ ])?(?:(?:I think|I believe|also|just|mostly|usually|often|sometimes|is|was|better)[ ])*"
    r"(?:(?:goes|went|going) by|known as|nicknamed|alias|a\.?k\.?a\.?|whom? (?:everyone|everybody|people|they) calls?|calls? (?:him|her)self)"
    r"(?: the (?:nick)?name(?: of)?)?,?[ ][\"“'‘]?(?:[Tt]he )?"
)
# Dwayne "Tank" Morris
_NICKNAME_INSIDE = re.compile(rf"(?<!\w)(?P<first>{_WORD})[ ][\"“]{_NAME}[\"”][ ](?P<last>{_WORD})")
_HE_IS = re.compile(r"(?:^|[.!?][\"”'’]?\s)(?:He|She)(?:['’]s| is| was) an? [^.!?]*$")
_IS_A_CAR = re.compile(rf"\b(?:(?:19|20)\d\d|{COLOR})[ ](?=(?:{MAKE})\b)")


@dataclass
class _Person:
    words: set[str] = field(default_factory=set)
    title: str | None = None
    polite: str | None = None
    is_narrator: bool = False
    is_relative: bool = False        # "my wife, Anna Smith"
    is_their_relative: bool = False  # "his wife, Anna Smith"
    said: list[str] = field(default_factory=list)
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


class DetailsLostError(Exception):
    """The labelled narrative and the details would not give the narrative back."""


# Changes to a text: start, end and new words, in order and without overlap
_Changes = list[tuple[int, int, str]]


def _apply(text: str, changes: _Changes) -> str:
    out, position = [], 0
    for start, end, new in changes:
        out += [text[position:start], new]
        position = end
    return "".join([*out, text[position:]])


def _before(changes: _Changes, start: int, end: int) -> tuple[int, int]:
    """Where a part of the changed text stood before. What was changed counts as a whole."""
    moved = 0  # How much longer the text became, up to here
    first, last = None, None
    for old_start, old_end, new in changes:
        new_start = old_start + moved
        new_end = new_start + len(new)
        if first is None and (start < new_end or start == new_start):
            first = old_start if start >= new_start else start - moved
        if last is None and end <= new_end:
            last = old_end if end > new_start else end - moved
        moved = new_end - old_end
    return start - moved if first is None else first, end - moved if last is None else last


def _after(changes: _Changes, position: int) -> int:
    """Where a place outside all changes stands afterwards."""
    return position + sum(len(new) - (end - start) for start, end, new in changes if end <= position)


@dataclass
class CleanText:
    """A narrative without identifiers, and how to label what replaced them."""

    text: str                                # What the pipeline works on
    labelled: str                            # The same narrative as a reader sees it
    unsure: list[str]                        # Words that stayed, but could be names
    left_out: int                            # Sentences in another language
    details: SeparatedDetails | None = field(repr=False)  # What was taken out, if asked for
    replaced: list[str]                      # The kinds that were replaced, in words
    _find: Callable[[str], _Changes]         # The stand-ins in any text, and their labels
    phones: dict[str, str] = field(default_factory=dict)  # Stand-ins for phone numbers, and their labels

    def finish(self, result: TransformResult) -> TransformResult:
        """Turn stand-ins into labels in every part of the result."""
        finished = _relabel(result, self._find, self.text)
        finished.cleaned_input = self.labelled
        finished.details = self.details and _with_owners(self.details, finished.entities)
        if not self.replaced:
            return finished  # Everything stays in the report; the details are only listed
        what = " and ".join(filter(None, [", ".join(self.replaced[:-1]), self.replaced[-1]]))
        notice = f"CLEAN REPORT: {what} were replaced.\n{NOTICE}"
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


def _with_owners(found: SeparatedDetails, people: list[Entity]) -> SeparatedDetails:
    """Say whose badge it is, as the report does. A person who was dropped is not mentioned."""
    of: dict[str, str] = {}
    for person in people:
        if not person.badge_number:
            continue
        # "Officer 1" in a clean report, else "Officer Daniel Marsh"
        fitting = {
            len(said): d.label for d in found.details if d.kind == "person"
            for said in (d.label, *d.said) if re.search(rf"\b{re.escape(said)}(?!\w)", person.label or "")
        }
        if fitting:
            owner = fitting[max(fitting)]
            of |= {d.label: owner for d in found.details if d.type == "badge" and person.badge_number in (d.label, *d.said)}
    return replace(found, details=tuple(replace(d, of=of.get(d.label)) for d in found.details))


@dataclass
class _Edit:
    """One detail in the narrative, and what stands in for it."""

    start: int
    end: int
    stand_in: str
    kind: str
    labels: tuple[str, ...] = ()


def _rest(edit: _Edit, start: int, end: int, narrative: str) -> list[_Edit]:
    """What is left of it if a part gets a label of its own: "118 Elm Street" is then "Elm Street"."""
    first, last = max([(edit.start, start), (end, edit.end)], key=lambda part: part[1] - part[0])
    said = narrative[first:last]
    first += len(said) - len(said.lstrip())
    last -= len(said) - len(said.rstrip())
    return [replace(edit, start=first, end=last)] if first < last else []


def clean_text(text: str, choices: Mapping[str, str] = NAMES_AND_NUMBERS, *, keep_details: bool = False) -> CleanText:
    """
    Take identifiers out of ``text``.

    Args:
        choices: For each of `KINDS`: ``inline`` (stays), ``separate`` or ``drop``. A kind that is
            missing stays.
        keep_details: Also return what was found. A dropped kind is never in there. With
            nothing dropped, the details and the labelled text give the narrative back exactly.
    """
    narrative = unicodedata.normalize("NFC", text)  # "é" as one letter
    replaced = {kind for kind in KINDS if choices.get(kind, "inline") != "inline"}
    foreign = find_foreign(narrative) if replaced else []
    base = blank(narrative, foreign)
    edits, people, found, labels, unsure = _find_edits(base, replaced, everything=keep_details)

    inline = [e for e in edits if e.kind not in replaced]
    wanted = [e for e in edits if e.kind in replaced]
    first_step: _Changes = [(e.start, e.end, e.stand_in) for e in wanted]
    stand_in = _apply(base, first_step)

    changes_to_labels = _labeller(
        people if "person" in replaced else [],
        {e.stand_in: e.labels[0] for e in wanted if e.kind == "number"}, labels,
    )

    last_step = changes_to_labels(stand_in)
    labelled = _apply(stand_in, last_step)
    if _is_left(labelled, wanted, people, labels):
        raise StandInLeftError
    phones = {d.label for d in found if d.type == "phone"}
    kept = [w for w in dict.fromkeys(unsure) if re.search(rf"\b{re.escape(w)}\b", labelled)] if "person" in replaced else []

    details = None
    if keep_details:
        mentions = _mentions(narrative, last_step, lambda a, b: _before(first_step, a, b), found)
        for number, sentence in enumerate(foreign, 1):
            found.append(Detail(f"Sentence {number}", "sentence", (narrative[sentence.start : sentence.end],)))
            inline.append(_Edit(sentence.start, sentence.end, "", "sentence", (f"Sentence {number}",)))
        for edit in inline:
            start, end = (_after(last_step, _after(first_step, n)) for n in (edit.start, edit.end))
            mentions.append(Mention(start, end, narrative[edit.start : edit.end], edit.labels))
        mentions.sort(key=lambda m: m.start)
        if _apply(labelled, [(m.start, m.end, m.said) for m in mentions]) != narrative:
            raise DetailsLostError
        details = _without_dropped(found, mentions, {k for k in KINDS if choices.get(k) == "drop"})
    return CleanText(
        text=stand_in, labelled=labelled, unsure=kept, left_out=len(foreign), details=details,
        replaced=[word for k in KINDS if k in replaced for word in _CALLED[k]], _find=changes_to_labels,
        phones={e.stand_in: e.labels[0] for e in wanted if e.kind == "number" and e.labels[0] in phones},
    )


def _without_dropped(found: list[Detail], mentions: list[Mention], dropped: set[str]) -> SeparatedDetails:
    """A sentence in another language can hold a name of any kind, so it goes with the first one."""
    if dropped:
        dropped |= {"sentence"}
    kept = {d.label for d in found if d.kind not in dropped}
    return SeparatedDetails(
        tuple(d for d in found if d.label in kept),
        tuple(m for m in mentions if set(m.labels) <= kept),
    )


def _is_left(labelled: str, wanted: list[_Edit], people: list[_Person], labels: Labels) -> bool:
    kinds = {e.kind for e in wanted}
    lower = labelled.lower()
    names = {n.lower() for p in people for n in (p.first, p.last)} if "person" in kinds else set()
    return (
        any(n in lower for n in names | set(labels.words))
        or any(e.stand_in in labelled for e in wanted if e.kind == "number")
        or any(True for _ in labels.changes(labelled))
    )


def _find_edits(
    text: str, replaced: set[str], *, everything: bool
) -> tuple[list[_Edit], list[_Person], list[Detail], Labels, list[str]]:
    """All details in the narrative, whether they stay or not."""
    narrative = text
    steps: list[_Changes] = [[
        (m.end() - 1, m.end(), "") for m in re.finditer(r"\b(?:[Oo]fficer|[Dd]eputy|[Tt]rooper) #(?=\d{3,8}\b)", text)
    ]]
    text = _apply(text, steps[0])
    # "118 Elm Street" is one place, unless only the number has to go
    skipped = set() if "number" in replaced and "place" not in replaced else {"house number"}
    numbers, kinds, changes = _replace_numbers(text, skipped)
    steps += changes
    for change in changes:
        text = _apply(text, change)
    doc = get_nlp()(text)
    named = find_named(doc)
    mentions, unsure = _find_names(doc, named)
    people = _join_nicknames(doc, _group(text, mentions), mentions)
    _assign(people, text)

    def narrators_words(start: int, end: int) -> tuple[int, int]:
        """Where this part of the text being worked on stood in the narrative."""
        for step in reversed(steps):
            start, end = _before(step, start, end)
        return start, end

    owners = _owners(people)
    names = _name_changes(text, owners, _all_mentions(doc, mentions, owners, unsure, named))
    needed = everything or bool(replaced - {"person", "number"})
    things = find_things(doc, named, [n[:2] for n in names]) if needed else []
    labels = assign(things, text, narrative, replaced)

    edits: list[_Edit] = []
    for start, end, stand_in, who in names:
        start, end = narrators_words(start, end)
        edits.append(_Edit(start, end, stand_in, "person", tuple(p.label for p in who)))
        if len(who) == 1:
            who[0].said.append(narrative[start:end])
    for thing in things:
        edits.append(_Edit(*narrators_words(thing.start, thing.end), thing.stand_in, thing.kind, (thing.label,)))

    places = [(n, *narrators_words(*m.span())) for m in re.finditer("|".join(numbers) or r"(?!)", text) for n in [m.group()]]
    number_labels, found = _label_numbers([(n, kinds[n], narrative[start:end]) for n, start, end in places], narrative)
    for number, start, end in places:
        around = next((e for e in edits if e.kind != "number" and e.start < end and start < e.end), None)
        if around is not None:
            if "number" not in replaced or around.kind in replaced:
                continue  # It stays, or goes with what it is a part of
            edits.remove(around)
            edits += _rest(around, start, end, narrative)
        edits.append(_Edit(start, end, number, "number", (number_labels[number],)))
    edits.sort(key=lambda e: e.start)

    used = {name for e in edits for name in e.labels}
    said: dict[str, list[str]] = {}
    for edit in edits:
        said.setdefault(edit.labels[0], []).append(narrative[edit.start : edit.end])
    details = [Detail(p.label, "person", tuple(dict.fromkeys(p.said)), title=p.title) for p in people if p.said]
    details += [d for d in found if d.label in used]
    details += [
        Detail(t.label, t.kind, tuple(dict.fromkeys(said[t.label])), type=t.type)
        for t in {t.label: t for t in reversed(things)}.values() if t.label in said
    ][::-1]
    return edits, people, details, labels, unsure


def _owners(people: list[_Person]) -> dict[str, list[_Person]]:
    owners: dict[str, list[_Person]] = {}
    for person in people:
        for word in person.words:
            owners.setdefault(word, []).append(person)
    return owners


def _name_changes(
    text: str, owners: dict[str, list[_Person]], spans: list[tuple[int, int]]
) -> list[tuple[int, int, str, list[_Person]]]:
    """Every name, its stand-in, and who it can be."""
    result: list[tuple[int, int, str, list[_Person]]] = []
    for name_start, name_end in spans:
        words = _words(text[name_start:name_end])
        # "Hanson4e" in a scanned text: what is glued to a name goes with it
        start = name_start
        while start and (text[start - 1].isalnum() or text[start - 1] == "_"):
            start -= 1
        end = name_end + len(re.match(r"\w*", text[name_end:]).group())  # type: ignore[union-attr]
        if result and start < result[-1][1]:
            continue  # Two names in one garbled word: it has a label already
        candidates = [p for p in owners[words[-1]] if set(words) <= p.words] or owners[words[-1]]
        # "Marsh" with two Marshes: say so rather than choose one
        narrowed = _narrow(candidates, _title_before(text, start))
        result.append((start, end, _stand_in(narrowed, words), narrowed))
    return result


def _mentions(
    narrative: str, labels: _Changes, narrators_words: Callable[[int, int], tuple[int, int]], details: list[Detail],
) -> list[Mention]:
    """Every label in the text, with the words it stands for."""
    known = {d.label for d in details}
    numbers = {d.label.split()[-1]: d.label for d in details if d.kind == "person"}
    found: list[tuple[int, int, int, int, list[str]]] = []
    moved = 0
    for start, end, new in labels:
        said_start, said_end = narrators_words(start, end)
        new_start = start + moved
        moved += len(new) - (end - start)
        # "Sergeant 1" is the person whose label is "Officer 1"
        who = [new] if new in known else [numbers[n] for n in re.findall(r"\d+", new) if n in numbers]
        if found and said_start < found[-1][3]:
            # "Person 1 or Person 2" stands for one word
            previous = found.pop()
            found.append((previous[0], new_start + len(new), previous[2], max(previous[3], said_end), previous[4] + who))
        else:
            found.append((new_start, new_start + len(new), said_start, said_end, who))
    return [Mention(a, b, narrative[c:d], tuple(dict.fromkeys(who))) for a, b, c, d, who in found]


def _words(name: str) -> list[str]:
    """The words of a name, in their usual spelling: "marcus" and "Marcus" are one name."""
    words = re.findall(r"[^\W\d_][\w'’-]*|\d+", re.sub(r"['’]s\b", "", name))
    if name.islower():
        return [w.capitalize() for w in words]
    words = [re.sub(r"[^\W\d_]+", lambda m: m.group().capitalize(), w) if w.isupper() and len(w) > 2 else w for w in words]
    return [w for w in words if w[0].isupper() or w.isdigit()]


def _find_names(doc: Doc, named: list[Thing]) -> tuple[list[_Mention], list[str]]:
    """Every name, and the words that stay although they could be one."""
    text = text_of(doc)
    found: list[_Mention] = []

    def add(start: int, end: int, title: str | None = None, *, narrator: bool = False) -> None:
        word = re.match(r"\w*", text[end:])
        end += len(word.group()) if word else 0  # "René", never "Ren"
        trimmed = _trim(text, start, end, titled=title is not None, alone=uses_many_capitals(doc))
        if trimmed and not any(m.start < trimmed[1] and trimmed[0] < m.end for m in found):
            found.append(_Mention(*trimmed, title, narrator))

    for match in _NARRATOR.finditer(text):
        add(*match.span("names" if match["names"] else "full"), narrator=True)
    for match in _NICKNAME_INSIDE.finditer(text):
        last = match["last"].lower()
        if match["first"].lower() in FIRST_NAMES and (last in SURNAMES or not is_english(last)):
            before = _title_before(text, match.start())
            add(*match.span(), {k: v.lower() for k, v in PLURAL_TITLES.items()}.get(before, before) if before else None)
    for pattern in (_TITLED, _NUMBERED_OFFICER):
        for match in pattern.finditer(text):
            title = match["title"].lower()
            title = {k: v.lower() for k, v in PLURAL_TITLES.items()}.get(title, title)
            start = match.start("names")
            for name in _NAME_OR_NUMBER.finditer(match["names"]):
                for part in _name_parts(doc, start + name.start(), start + name.end(), titled=True):
                    add(*part, title)
                if match["title"].lower() not in PLURAL_TITLES:
                    break  # In "Officer Hanson and Jamal Price", Jamal is no officer
    for relation in find_relations(text):
        add(relation.start, relation.end)
    for match in _INTRODUCED.finditer(text):
        add(*match.span("names"))
    found += [
        _Mention(*match.span("name")) for match in _TITLE_AS_NAME.finditer(text)
        if not any(m.start < match.end("name") and match.start("name") < m.end for m in found)
    ]
    for pattern in _NICKNAMES:
        for match in pattern.finditer(text):
            first = match["name"].split()[0].lower()
            if match.groupdict().get("tag") and first not in FIRST_NAMES and is_english(first):
                continue  # A name tag that says "Trainee"
            add(*match.span("name"))
    unsure: list[str] = []
    cars = {match.end() for match in _IS_A_CAR.finditer(text)}  # "A silver 2015 Kia Sedona" is no Kia
    for part in (p for match in _CAPITALIZED.finditer(text) for p in _name_parts(doc, *match.span())):
        if part[0] in cars or _is_a_block(text, *part):
            continue
        span = _without_ordinary_start(text, *part)
        trimmed = _trim(text, *span, alone=uses_many_capitals(doc))
        if trimmed is None and _is_first_and_last(text[slice(*span)]):
            verdict = judge_like_a_place(doc, *span)
            if verdict is Verdict.PERSON:
                found.append(_Mention(*span))
            elif verdict is Verdict.UNSURE:
                unsure.append(text[slice(*span)])
        if trimmed is None:
            # "Library Supervisor Daniel Marsh": a title whose first word is never a
            # person, so the whole phrase is rejected. The grammar model still sees the
            # name at the end; take it when it is a first-and-last name.
            tail = _ner_tail(doc, text, span, found)
            if tail is not None:
                found.append(_Mention(*tail))
            continue
        if any(m.start < trimmed[1] and trimmed[0] < m.end for m in found):
            continue
        whole = trimmed[1] + len(re.match(r"\w*", text[trimmed[1] :]).group())  # type: ignore[union-attr]
        if whole > trimmed[1] and text[trimmed[0] : whole] in {text[m.start : m.end] for m in found}:
            found.append(_Mention(trimmed[0], whole))  # "QuickFlip22" again, not a new "QuickFlip"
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
    found = [m for m in found if not _is_part(m.start, m.end, named)]  # "Rosie's Diner" is no Rosie
    return sorted(found, key=lambda m: m.start), unsure


def _is_part(start: int, end: int, named: list[Thing]) -> bool:
    return any(t.start < end and start < t.end for t in named)


def _ner_tail(doc: Doc, text: str, span: tuple[int, int], found: list[_Mention]) -> tuple[int, int] | None:
    """
    The person's name at the end of a capitalized phrase the trimmer rejected.

    "Library Supervisor Daniel Marsh": "Library" is never a person, so the whole
    phrase is dropped, and the name with it. The grammar model still marks "Daniel
    Marsh" as a person. Take that mark when, and only when, the marked words end the
    phrase and read as a first and a last name — "Maple Drive" is marked too, but
    "Drive" is no surname.
    """
    for ent in doc.ents:
        if ent.label_ != "PERSON" or ent.end_char != span[1] or ent.start_char < span[0]:
            continue
        words = ent.text.lower().split()
        if len(words) < 2 or words[0] not in FIRST_NAMES or words[-1] not in SURNAMES:
            continue
        if any(m.start < ent.end_char and ent.start_char < m.end for m in found):
            continue
        return ent.start_char, ent.end_char
    return None


def _name_parts(doc: Doc, start: int, end: int, *, titled: bool = False) -> Iterator[tuple[int, int]]:
    """The whole phrase; only the names in it where Every Word Has A Capital."""
    if not uses_many_capitals(doc):
        yield start, end
        return
    part: list[re.Match[str]] = []
    for word in [*re.compile(r"\S+").finditer(text_of(doc), start, end), None]:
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
        # "At Walmart Officer Marsh", "at 9 PM Officer Marsh": his name starts after his title
        span = max([span[0], *(m.start for m in found if m.title and span[0] <= m.start < span[1])]), span[1]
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


def _is_first_and_last(name: str) -> bool:
    words = name.lower().split()
    return len(words) == 2 and words[0] in FIRST_NAMES


def _trim(
    text: str, start: int, end: int, *, titled: bool = False, alone: bool = False
) -> tuple[int, int] | None:
    """The part of ``text[start:end]`` that is a person's name, if any."""
    # Read the whole capitalized phrase: "Mary" in "St. Mary's Hospital" is no person
    after = re.match(rf"(?:['’]s)?(?:[ ]{_WORD})*", text[end:])
    phrase = (text[start:end] + (after.group() if after else "")).lower()
    if alone:  # Where Every Word Has A Capital, the next ones say nothing
        phrase = text[start:end].lower() if " " in text[start:end] else ""
    elif titled and (" " not in text[start:end] or _is_first_and_last(text[start:end])):
        phrase = after.group().lower() if after else ""  # "Officer Park" and "Officer Daniel Park" are no parks
    if _NOT_A_PERSON & set(re.findall(r"\w+", phrase)):
        return None
    if re.search(r"\bSt\.? $", just_before(text, start)):
        return None
    # "marcus johnson" in a text without capitals
    lower_names = set(text[start:end].split()) if text[start:end].islower() else set()
    words = [
        m for m in re.finditer(r"[^\W\d_][\w'’-]*\.?|\d+", text[start:end])
        if m.group()[0].isupper() or m.group().isdigit() or m.group() in lower_names
    ]
    # "Officer Black", "Daniel White"; not "a Black man"
    if words and words[-1].group().lower() in COLORS and (
        (titled and len(words) == 1) or (len(words) > 1 and words[-2].group().lower() in FIRST_NAMES)
    ) and not re.match(r"[ ](?:wo)?m[ae]n\b|[ ](?:fe)?males?\b|[ ]people\b", text[end:]):
        return start + words[0].start(), start + words[-1].end()
    if words and words[0].group() in {"AM", "PM"} and re.search(r"\d ?$", text[: start + words[0].start()]):
        words.pop(0)
    # "Maintenance Manager Gerald Pike" is Gerald Pike
    job = max((i for i, w in enumerate(words) if w.group().lower() in _JOBS), default=-1)
    words = words[job + 1 :]
    # "In Dayton, Ohio Daniel Marsh left", "Supervisor of Rentals Thomas Peck"
    if (
        len(words) > 2 and words[1].group().lower() in FIRST_NAMES and (word := words[0].group().lower()) not in FIRST_NAMES
        and (is_company(word) or is_place_name(word) or (is_english(word) and word not in SURNAMES))
    ):
        words.pop(0)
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
        said = mention.title if mention.title in ROLE_TITLES else introduced_as(text, mention.start)
        if said and not person.title:
            person.title = ROLE_TITLES[said]
        person.polite = person.polite or polite
        person.is_narrator |= mention.is_narrator
        person.is_relative |= relation is not None
        person.is_their_relative |= relation is not None and bool(relation["theirs"])

    def first_mention(person: _Person) -> int:
        return min(m.start for m in mentions if set(_words(text[m.start : m.end])) <= person.words)

    return sorted(people, key=first_mention)


def _join_nicknames(doc: Doc, people: list[_Person], mentions: list[_Mention]) -> list[_Person]:
    """
    "Sparks," whose real name is Angela Drew: one person.

    Only where the narrator says so. Two labels for one person are a smaller mistake than
    one label for two, so everything unclear stays apart.
    """
    text = text_of(doc)
    introduced = {m.start("name") for pattern in _NICKNAMES for m in pattern.finditer(text)}
    ordered = sorted(mentions, key=lambda m: m.start)

    def who(mention: _Mention) -> _Person | None:
        words = set(_words(text[mention.start : mention.end]))
        fitting = [p for p in people if words and words <= p.words]
        return fitting[0] if len(fitting) == 1 else None

    nicknames = [
        p for m in ordered
        if (m.start in introduced or (text[max(0, m.start - 4) : m.start].lower() == "the " and m.start - 4 in introduced))
        and (p := who(m)) is not None
    ]
    for first, second in pairwise(ordered):
        one, other = who(first), who(second)
        if one is None or other is None or one is other or one.is_narrator or other.is_narrator:
            continue
        gap = text[first.end : second.start]
        same = False
        if any(p is one for p in nicknames) and not _SOMEBODY_ELSE.search(re.sub(r"\([^)]*\)", "", gap)):
            same = bool(
                _REAL_NAME_FOLLOWS.fullmatch(gap) or _NAMED_FOLLOWS.fullmatch(gap)
                # "Goes by "Bull," was screaming. His name is ...": Bull has to be who that sentence is about
                or ((next_one := _NEXT_SENTENCE.fullmatch(gap)) and _is_subject(doc, first.start)
                    and not _is_other_gender(text[: first.start], next_one["whose"]))
            )
        if any(p is other for p in nicknames):
            is_only_one = len({id(who(m)) for m in ordered if m.start < second.start}) == 1
            same = same or bool(
                (_NICKNAME_FOLLOWS.fullmatch(gap) and not re.search(r"\bof $", text[: first.start]))
                or (is_only_one and gap.count(". ") == 1 and _HE_IS.search(text[: second.start]) and not _SOMEBODY_ELSE.search(gap.split(". ")[0]))
            )
        if same and not _differ(one.polite, other.polite):
            one.words |= other.words
            one.title, one.polite = one.title or other.title, one.polite or other.polite
            one.is_relative |= other.is_relative
            one.is_their_relative |= other.is_their_relative
            people = [p for p in people if p is not other]
            nicknames = [one if p is other else p for p in nicknames]
    return people


def _is_other_gender(before: str, whose: str) -> bool:
    """"A man who goes by "Tank" left. Her name is Ann": she is somebody else."""
    sentence = re.split(r"[.!?\n]", before)[-1]
    found = re.findall(r"\b(?:(man|guy|boy|gentleman|male)|(woman|lady|girl|female))\b", sentence, re.IGNORECASE)
    return bool(found) and ((whose == "His" and bool(found[-1][1])) or (whose == "Her" and bool(found[-1][0])))


def _is_subject(doc: Doc, start: int) -> bool:
    """Whether the sentence is about the one named here: "a man who goes by "Bull" was screaming"."""
    token = next(t for t in doc if t.idx <= start < t.idx + max(len(t.text), 1))
    return any(t.dep_ in {"nsubj", "nsubjpass"} and t.head.dep_ == "ROOT" for t in (token, *token.ancestors))


def _shares_surname(person: _Person, mention: _Mention, words: set[str]) -> bool:
    """"Agent Smith" is not "his wife, Anna Smith", and "Mrs. Hale" is not "Trooper Hale"."""
    if len(words) < len(person.words):
        if mention.title in ROLE_TITLES:
            return person.is_relative
        return mention.title in _POLITE_TITLES and person.is_their_relative
    if len(words) > 1:
        return False
    return bool(
        (person.title and not person.polite and mention.title in _POLITE_TITLES)
        or (person.polite and not person.title and mention.title in ROLE_TITLES)
    )


def _differ(a: str | None, b: str | None) -> bool:
    """Mr. Webb and Mrs. Webb are two people."""
    return (a in _MALE and b in _FEMALE) or (a in _FEMALE and b in _MALE)


def _assign(people: list[_Person], text: str) -> None:
    def unused(names: list[str]) -> Iterator[str]:
        """Never one that occurs in the text, not even inside a word: "Robin" in "disrobing"."""
        for length in count():  # Longer and longer, so that they never run out
            for ending in product(("ton", "field", "worth", "ham", "ley"), repeat=length):
                yield from (n for name in names if (n := name + "".join(ending)).lower() not in lower)

    lower = text.lower()

    # "Officer 1" in the narrative is somebody else
    taken = {
        int(n) for m in re.finditer(rf"\b(?:{_TITLE}|persons?|people)\.?[ ]\d+(?:(?:,|,? and| or)[ ]\d+)*", text, re.IGNORECASE)
        for n in re.findall(r"\d+", m.group())
    } | {
        int(n) for m in re.finditer(rf"\b(?:{'|'.join(PLURAL_TITLES)})[ ]\d+(?:(?:,|,? and| or)[ ]\d+)*", text, re.IGNORECASE)
        for n in re.findall(r"\d+", m.group())
    }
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
            while number in taken:
                number += 1
            person.label = f"{person.title or 'Person'} {number}"


def _all_mentions(
    doc: Doc, mentions: list[_Mention], owners: dict[str, list[_Person]], unsure: list[str], named: list[Thing]
) -> list[tuple[int, int]]:
    """Every place that names someone, also where only the first pass knew the name."""
    text = text_of(doc)
    spans = [(m.start, m.end) for m in mentions]
    known = "|".join(re.escape(w) for w in sorted(owners, key=len, reverse=True))

    nicknames = {match["name"] for pattern in _NICKNAMES for match in pattern.finditer(text)}
    capitals_say_something = not uses_many_capitals(doc)

    def is_kept(start: int, end: int) -> bool:
        """"in May" and "Mark my words" stay, also in a story about May and Mark."""
        if _is_a_block(text, start, end):
            return True
        word = text[start:end].lower()
        if (
            text[start:end] in nicknames and capitals_say_something and not starts_sentence(text, start)
            and re.search(r"[a-z,;] $", just_before(text, start)) and not re.match(rf"[ ][{UPPER}]", text[end:])
        ):
            return False  # "And Brick is his attack dog", after "everyone calls him Brick"
        if not (word in MONTHS or is_place_name(word) or is_english(word)) or _title_before(text, start):
            return False
        verdict = judge_known(doc, start, end)
        if verdict is Verdict.UNSURE:
            unsure.append(text[start:end])
            return True
        return verdict is Verdict.OTHER

    if known:
        for match in re.finditer(rf"\b(?:{known})(?:[ ](?:{known}))*\b", text):
            if not is_kept(*match.span()) and not any(s < match.end() and match.start() < e for s, e in spans) and _trim(
                text, *match.span(),
                # "Then Park left" is Officer Park, "Hyde Park" is not
                titled=_title_before(text, match.start()) is not None or not _in_a_longer_name(text, match.start()),
            ):
                spans.append(match.span())
        # "Coach left", if somebody goes by Coach. Not "Coach Miller"
        for word in (w for w in owners if w.lower() in ROLE_TITLES):
            spans += [
                match.span() for match in re.finditer(rf"\b{word}\b(?![ ][{UPPER}])", text)
                if not any(s < match.end() and match.start() < e for s, e in spans)
            ]
        # "MARCUS!" in a shout
        for match in re.finditer(rf"\b(?:{known.upper()})\b", text):
            if len(match.group()) > 2 and not any(s < match.end() and match.start() < e for s, e in spans):
                word = next(w for w in owners if w.upper() == match.group())
                owners[match.group()] = owners[word]
                spans.append(match.span())
    return sorted(s for s in spans if not _is_part(*s, named) and _words(text[s[0] : s[1]]) and _words(text[s[0] : s[1]])[-1] in owners)


def _is_a_block(text: str, start: int, end: int) -> bool:
    """"600 Block, Pine Avenue"."""
    return text[start:end] == "Block" and re.search(r"\d $", just_before(text, start)) is not None


def _in_a_longer_name(text: str, start: int) -> bool:
    before = re.search(rf"\b([{UPPER}]\w+) $", just_before(text, start))
    return before is not None and before.group(1).lower() not in _NEVER_A_NAME | {"if", "so", "while", "later", "that", "once"}


def _title_before(text: str, start: int) -> str | None:
    before = re.search(rf"\b({_TITLE}){_DOT}[ ]$", just_before(text, start), re.IGNORECASE)
    return before.group(1).lower() if before else None


def _narrow(candidates: list[_Person], title: str | None) -> list[_Person]:
    if title in ROLE_TITLES:
        candidates = [p for p in candidates if p.title == ROLE_TITLES[title]] or candidates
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


_ENDS_WITH_TITLE = re.compile(rf"\b{_TITLE}{_DOT}[ \t]*(?:\n?[ \t]+|\n)$", re.IGNORECASE)


def _with_title(text: str, start: int) -> int:
    """Where "Officer Blake" starts, if ``start`` is where "Blake" does."""
    before = max(0, start - 40)
    title = _ENDS_WITH_TITLE.search(text[before:start]) if text[start - 1 : start].isspace() else None
    return before + title.start() if title else start


def _labeller(people: list[_Person], numbers: dict[str, str], things: Labels) -> Callable[[str], _Changes]:
    """A function that finds every stand-in in a text and says which label takes its place."""
    labels = {n.lower(): p.label for p in people for n in (p.first, p.last)}
    if not labels and not numbers and not things.words and not things.dates:
        return lambda _: []
    # First and last name of one person. Two names in a row can be two people
    name = "|".join([rf"{p.first}\s+{p.last}" for p in people] + list(labels)) or r"(?!)"
    names = re.compile(rf"\b(?P<name>{name})\b", re.IGNORECASE)
    group = re.compile(
        rf"\b(?P<title>{'|'.join(PLURAL_TITLES)})\s+(?P<names>(?:{name})"
        rf"(?:(?:,\s+|,?\s+(?:and|or)\s+)(?:{name}))*)\b", re.IGNORECASE
    )
    removed = re.compile("|".join(re.escape(n) for n in numbers) or r"(?!)", re.IGNORECASE)

    def one(match: re.Match[str]) -> str:
        # The title goes too: "Sergeant Blake" is "Officer 3" if the narrator first said "Officer Blake"
        return labels[match["name"].split()[0].lower()]

    def several(match: re.Match[str]) -> str:
        only_numbers = re.sub(
            name,
            lambda m: labels[m.group().split()[0].lower()].split()[-1],
            match["names"], flags=re.IGNORECASE,
        )
        return f"{match['title']} {only_numbers}"

    def changes(text: str) -> _Changes:
        found: _Changes = []
        # Most strings hold no stand-in. To look for a word is much faster than to try a pattern
        lower = text.lower()
        if any(n in lower for n in labels):
            if any(t in lower for t in PLURAL_TITLES):
                found += [(*m.span(), several(m)) for m in group.finditer(text)]
            here = [(_with_title(text, m.start()), m.end(), one(m)) for m in names.finditer(text)]
            found += [c for c in here if not any(c[0] < f[1] and f[0] < c[1] for f in found)]
        if any(n in text for n in numbers):
            here = [(*m.span(), numbers[m.group()]) for m in removed.finditer(text)]
            found += [c for c in here if not any(c[0] < f[1] and f[0] < c[1] for f in found)]
        for change in things.changes(text):
            if not any(change[0] < f[1] and f[0] < change[1] for f in found):
                found.append(change)
        return sorted(found)

    return changes


# =============================================================================
# Numbers
# =============================================================================

_KINDS = (
    r"badge|shield|employee|staff|student|case|file|complaint|report|incident|license|licence|passport|"
    r"account|policy|social security|registration|plate|license plate|licence plate|medical record|"
    r"driver['’]s license|serial|unit|warrant|claim|id|"
    # Step 4 found these introduced with a kind word far from the value, or with a
    # kind word the list did not have: "citation number SP-2022-11093", "my complaint
    # reference number with the district is NBE-2023-0991".
    r"citation|reference|confirmation|tracking|ticket|grievance|filing|intake|fleet|order|log|"
    r"hotline|statement|chargeback"
)
# "Was 1200 dollars", "is 100% sure": an amount, and no number of anything
_AMOUNT = r"[ ]?%|[ ](?:(?!is\b|was\b|has\b|says\b)[a-z]+s|yen|percent|people|men|women|square|cubic)\b"
# "I had to order 150 chairs": these words are often no kind of number
_OFTEN_ORDINARY = {"order", "log", "filing", "statement", "intake", "ticket", "fleet", "tracking", "reference", "confirmation"}
_NUMBER_WORD = r"(?:number|no\.?|id|code|reference)"
_CODE = r"(?=[A-Z-]*\d)[A-Z0-9][A-Z0-9-]{2,}(?:[ ]\d{2,4}[A-Z]?)?"
_LONG_CODE = r"(?=(?:[A-Z-]*\d){3})(?=[\d-]*[A-Z])[A-Z0-9-]{6,}"
# Only with "number" or "ID" after it: "customer 150" and "a loan of 12000" are none
_KINDS_OF_NUMBER = (
    r"lease|chart|patient|member|membership|customer|client|department|invoice|booking|reservation|loan|receipt|permit|"
    r"docket|contract|card|meter|request|application|appointment|transaction|payment|shipment|delivery|personnel|user|"
    r"dispute|vest|appeal"
)
# "My case number with St. Mary's is": the period in "St." ends no sentence
_ON = r"(?:[^.\n]|(?<=\bSt)\.|(?<=\bDr)\.|(?<=\bM[rst])\.|(?<=\bMrs)\.)"
# "Badge or vest number", "appointment slip number"
_WIDER = r"(?:[ ](?:or|and)[ ][a-z]+|[ ](?:slip|form|card|sheet|record|file|receipt|confirmation|reference))?"
# "614-555-0289 ext. 204" is one number
_EXTENSION = r"(?:,?[ ](?i:extension|ext\.?|x)[ ]?#?\d{1,6})?"
_BY_PHONE = (
    r"(?:tele)?phoned?|cell|mobile|fax|call(?:ed|ing|s)?|text(?:ed|ing|s)?|dial(?:l?ed|l?ing|s)?|rang|reach(?:ed)?|contact(?:ed)?|"
    r"line|hotline|helpline|voicemail|(?:my|your|his|her|their|our|the)[ ](?:[a-z]+[ ])?number"
)
# What kind of number each pattern finds. None: the narrator's own word for it, "badge"
_NUMBERS: list[tuple[str | None, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("web address", re.compile(r"(?:https?://|www\.)\S+[\w/]")),
    ("phone", re.compile(rf"(?<![\w-])(?:\+?\d{{1,2}}[ .-]?)?(?:\(\d{{3}}\)|\d{{3}})[ ./-]?\d{{3}}[ .-]\d{{4}}{_EXTENSION}\b")),
    ("phone", re.compile(rf"(?<![\w-])(?:\+|0)\d(?:[ .-]?\d){{7,13}}{_EXTENSION}\b")),
    ("phone", re.compile(r"(?<![\w-])1-8\d\d-(?=[\d-]*[A-Z])[A-Z\d-]{6,10}\b")),  # "1-800-FLOWERS"
    ("extension", re.compile(r"\b(?i:extension|ext\.?)[ ](?P<value>\d{2,6})\b")),
    ("social security", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("plate", re.compile(
        r"\b(?i:plate|registration)(?:[ ](?i:number|no\.?))?(?:[ ](?i:is|was)|:)?[ ]"
        r"(?P<value>(?=[A-Z -]*\d)[A-Z0-9]{1,4}[ -]?[A-Z0-9]{2,5})\b"
    )),
    (None, re.compile(
        rf"\b(?P<kind>(?i:{_KINDS}))(?P<numbered>[ ](?i:{_NUMBER_WORD})(?:[ ]of)?)?(?P<is>[ ](?i:is|was)|:)?[ ]?#?[ ]?(?P<value>{_CODE})\b"
    )),
    # The kind word far from the value: "my complaint reference number with the district
    # is NBE-2023-0991", "her employee ID at Dunphy Properties LLC is DPL-0088". The gap
    # ends at a period, at another "is" and at the next word of this kind.
    (None, re.compile(
        rf"\b(?P<kind>(?i:{_KINDS}))[ ](?i:{_NUMBER_WORD})"
        rf"(?:(?!\b(?i:is|was|(?:{_KINDS})[ ]{_NUMBER_WORD})\b){_ON}){{1,60}}[ ](?i:is|was)[ ]#?(?P<value>{_CODE})\b"
        rf"(?!{_AMOUNT})"
    )),
    # Without "number", only what cannot be an amount: "my complaint with the city is OL-2023-0447"
    (None, re.compile(
        rf"\b(?P<kind>(?i:{_KINDS}))(?:(?!\b(?i:is|was|{_KINDS})\b)[^.\n]){{1,60}}[ ](?i:is|was)[ ]#?"
        rf"(?P<value>{_LONG_CODE}|\d{{2}}-\d{{4,}})\b(?!-)"
    )),
    # "My case number with TechZone corporate, TZC-2024-7712"
    (None, re.compile(
        rf"\b(?P<kind>(?i:{_KINDS}|{_KINDS_OF_NUMBER}))[ ](?i:{_NUMBER_WORD})"
        rf"(?:(?!\b(?i:is|was|(?:{_KINDS}|{_KINDS_OF_NUMBER})[ ]{_NUMBER_WORD})\b){_ON}){{0,60}}?[,:][ ]#?"
        rf"(?P<value>{_LONG_CODE}|(?!(?:19|20)\d\d-(?:19|20)\d\d\b)\d{{2,4}}-\d{{4,}})\b(?!-)"
    )),
    # "My lease number is GPM-4492", "department number AW-2201", "my lease number with the landlord is GPM-4492"
    (None, re.compile(
        rf"\b(?P<kind>(?i:{_KINDS_OF_NUMBER})){_WIDER}[ ](?i:{_NUMBER_WORD})"
        rf"(?:(?:[ ](?i:is|was|of)|:)?[ ]?#?[ ]?"
        rf"|(?:(?!\b(?i:is|was|(?:{_KINDS}|{_KINDS_OF_NUMBER})[ ]{_NUMBER_WORD})\b){_ON}){{1,60}}[ ](?i:is|was)[ ]#?)(?P<value>{_CODE})\b"
        rf"(?!{_AMOUNT})"
    )),
    # "Badge or vest number is 114", "employee badge number 22". Other short numbers can be an amount
    (None, re.compile(
        rf"\b(?P<kind>(?i:badge|shield|employee|staff)){_WIDER}[ ](?i:number|no\.?|id)(?:[ ](?i:is|was)|:)?[ ]#?(?P<value>\d{{1,8}})\b"
        rf"(?![.,:/-]\d|[ ]of\b|{_AMOUNT})"
    )),
    # "My parking permit NP-2024-0087"
    (None, re.compile(rf"\b(?P<kind>(?i:{_KINDS_OF_NUMBER}))[ ]#?(?P<value>{_LONG_CODE})\b(?!-)")),
    ("account", re.compile(
        r"\b(?i:user ?name|account name|screen name|login|handle)(?:[ ](?i:is|was)|:)[ ]@?(?P<value>\w[\w.-]+\w)"
    )),
    ("badge", re.compile(rf"\b(?i:{_TITLE})\.?[ ](?:{_WORD}[ ]){{1,2}}\(#?(?P<value>\d{{3,8}})\)")),
    # "He texted me from 6145550289", "the desk at 555-0142": only a call says that this is a phone number
    ("phone", re.compile(
        rf"\b(?i:{_BY_PHONE})\b"
        rf"(?:(?:(?!\b(?i:{_KINDS}|{_KINDS_OF_NUMBER})[ ](?i:{_NUMBER_WORD})\b){_ON}){{0,60}}?(?:[ ](?i:at|on|is|was|from)|(?i:number)|[,:(]))?"
        rf"[ ]?[(]?(?P<value>1?\d{{3}}[ .-]?\d{{7}}|\d{{3}}[.-]\d{{4}}{_EXTENSION})\b(?![-/]?\d|{_AMOUNT})"
    )),
    ("number", re.compile(r"\b(?i:number|no\.)[ ]#?(?P<value>\d{5,})\b")),
    ("birth date", re.compile(
        r"\b(?i:date of birth|dob|born on)(?:[ ](?i:is|was)|:)?[ ](?P<value>[\d/-]{6,10}|[A-Z][a-z]+ \d{1,2}(?:, \d{4})?)"
    )),
    ("house number", re.compile(
        r"\b(?P<value>\d{1,5}[A-Za-z]?)[ ](?=(?:[A-Z][a-z]+[ ]){1,3}"
        r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Lane|Ln|Court|Place|Way)\b)"
    )),
    ("apartment", re.compile(r"\b(?i:apartment|apt\.?|flat)[ ]#?(?P<value>\d+[A-Za-z]?|[A-Z]\d*)\b")),
]
_SAME_KIND = {
    "shield": "badge", "vest": "badge",
    "license plate": "plate", "licence plate": "plate", "registration": "plate", "licence": "license",
    "driver's license": "license", "id": "ID",
}


def _is_an_amount(match: re.Match[str]) -> bool:
    """"The ticket was 250 dollars", but not "badge 4471" or "ticket number 250"."""
    groups = match.groupdict()
    if "numbered" not in groups or groups["numbered"] or not groups["value"].isdigit():
        return False
    if not groups["is"] and groups["kind"].lower() not in _OFTEN_ORDINARY:
        return False
    return re.match(_AMOUNT, match.string[match.end():]) is not None


def same_number(kind: str, number: str) -> str:
    """Equal for two ways to write one number: "(614) 555-0289" and "+1 614 555 0289"."""
    if kind == "phone":
        digits = re.sub(r"[^\w]", "", re.sub(r"(?i),?[ ](?:extension|ext\.?|x)[ ]?#?", "x", number)).lower()
        return re.sub(r"^1(?=[2-9]\w{9})", "", digits)
    return re.sub(r"[\s().-]", "", number).lower() if kind == "plate" else number.lower()


def find_numbers(text: str) -> list[tuple[int, int, str]]:
    """Every identifying number: start, end and kind ("case", "plate", "phone")."""
    found: list[tuple[int, int, str]] = []
    for kind, pattern in _NUMBERS:
        for match in pattern.finditer(text):
            start, end = match.span("value") if "value" in pattern.groupindex else match.span()
            if _is_an_amount(match) or any(start < e and s < end for s, e, _ in found):
                continue
            own = kind or match["kind"].lower().replace("’", "'")
            found.append((start, end, _SAME_KIND.get(own, own)))
    return sorted(found)


def _replace_numbers(text: str, skipped: set[str]) -> tuple[list[str], dict[str, str], list[_Changes]]:
    """
    A stand-in number for every identifying one.

    Returns the stand-ins, the kind of each, and the changes that put them into the text.
    """
    kinds: dict[str, str] = {}
    steps: list[_Changes] = []
    candidate = 90001
    for kind, pattern in _NUMBERS:
        if kind in skipped:
            continue
        step: _Changes = []
        for match in pattern.finditer(text):
            start, end = match.span("value") if "value" in pattern.groupindex else match.span()
            if text[start:end] in kinds or _is_an_amount(match):
                continue
            while str(candidate) in text:
                candidate += 1
            own = kind or match["kind"].lower().replace("’", "'")
            kinds[str(candidate)] = _SAME_KIND.get(own, own)
            step.append((start, end, str(candidate)))
            candidate += 1
        text = _apply(text, step)
        steps.append(step)
    return list(kinds), kinds, steps


def _label_numbers(found: list[tuple[str, str, str]], narrative: str) -> tuple[dict[str, str], list[Detail]]:
    """
    A label for each stand-in number, and what it stands for. The same number has the same label.

    ``found`` has stand-in, kind and the narrator's number, in the order of the text.
    """
    labels: dict[str, str] = {}
    same: dict[tuple[str, str], str] = {}
    said: dict[str, list[str]] = {}
    kind_of: dict[str, str] = {}
    seen: Counter[str] = Counter()
    for stand_in, kind, number in found:
        key = (kind, same_number(kind, number))
        if key not in same:
            while key not in same or same[key] in narrative:  # The narrator can write "[Badge 1]" too
                seen[kind] += 1
                same[key] = f"[{kind[0].upper()}{kind[1:]} {seen[kind]}]"
        label = labels[stand_in] = same[key]
        said.setdefault(label, []).append(number)
        kind_of[label] = kind
    return labels, [
        Detail(label, "number", tuple(dict.fromkeys(numbers)), type=kind_of[label].lower())
        for label, numbers in said.items()
    ]


# =============================================================================
# The result
# =============================================================================

def _relabel(result: TransformResult, find: Callable[[str], _Changes], text: str) -> TransformResult:
    segments = {s.id: s.text for s in result.segments}

    known: dict[str, str] = {}  # The result repeats most of its strings

    def labelled(words: str) -> str:
        if words not in known:
            known[words] = _apply(words, find(words))
        return known[words]

    steps: dict[str, _Changes] = {}

    def moved(source: str, offset: int, *, is_end: bool) -> int:
        """Where a position stands afterwards. One inside a name moves to the edge of its label."""
        if source not in steps:
            steps[source] = find(source)
        shift = 0
        for start, end, new in steps[source]:
            if offset <= start:
                break
            if offset < end:
                return start + shift + (len(new) if is_end else 0)
            shift += len(new) - (end - start)
        return offset + shift

    def visit(value: Any, source: str) -> Any:
        if value is None or isinstance(value, (Enum, int, float)):
            return value
        if isinstance(value, str):
            return labelled(value)
        if isinstance(value, dict):
            return {visit(k, source): visit(v, source) for k, v in value.items()}
        if isinstance(value, (list, tuple, set)):
            return type(value)(visit(v, source) for v in value)
        if isinstance(value, BaseModel):
            names: Iterable[str] = type(value).model_fields
        elif dataclasses.is_dataclass(value) and not isinstance(value, type):
            names = value.__dataclass_fields__
        else:
            return value

        own = getattr(value, "segment_id", None) or getattr(value, "source_segment_id", None)
        positions = segments.get(own, source) if isinstance(own, str) else source
        # What a segment contains is counted from the start of that segment
        inner = segments.get(getattr(value, "id", ""), positions)
        changes = {}
        for name in names:
            old = getattr(value, name)
            if old is None or isinstance(old, (bool, float, Enum)):
                continue
            if name in {"start_char", "end_char", "start_offset", "end_offset"} and isinstance(old, int):
                changes[name] = moved(positions, old, is_end=name.startswith("end"))
            else:
                changes[name] = visit(old, inner)
        if isinstance(value, BaseModel):
            return value.model_copy(update=changes)
        return dataclasses.replace(value, **changes)

    cleaned: TransformResult = visit(result, text)
    return cleaned
