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
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from nnrt.ir.enums import DiagnosticLevel
from nnrt.ir.schema_v0_1 import Diagnostic
from nnrt.nlp.referents import FEMALE_FIRST_NAMES, MALE_FIRST_NAMES
from nnrt.nlp.relations import RELATIONS, find_relations
from nnrt.nlp.spacy_loader import get_nlp

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

    from nnrt.ir.schema_v0_1 import TransformResult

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
}
_PLURAL_TITLES = {f"{t}s": label for t, label in _ROLE_TITLES.items()} | {"deputies": "Deputy"}
_POLITE_TITLES = {"mr", "mrs", "ms", "miss", "mx", "sir", "madam"}
_MALE, _FEMALE = {"mr", "sir"}, {"mrs", "ms", "miss", "madam"}

_WORD = r"(?:[A-ZÀ-Þ]\.|[A-ZÀ-Þ](?:['’](?=[A-ZÀ-Þ]))?[A-Za-zÀ-ÿ]+(?:[-'’](?!s\b)[A-Za-zÀ-ÿ]+)*)"
_AFTER_RELATION = re.compile(rf"(?P<theirs>\b(?:his|her|their) |['’]s )?\b(?:{RELATIONS}),?[ ](?:(?:named|called)[ ])?$")
_NAME = rf"{_WORD}(?:[ ](?:(?:de|da|del|van|von|bin|al|la)[ ])*{_WORD})*"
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
    "february", "march", "april", "may", "june", "july", "august", "september", "october",
    "november", "december", "christmas", "thanksgiving", "easter", "english", "spanish", "french",
    "black", "white", "hispanic", "asian", "american", "god", "jesus", "i", "reporter", "ptsd",
    "the", "a", "an", "my", "his", "her", "their", "our", "he", "she", "they", "it", "we", "you",
    "then", "when", "and", "but", "on", "in", "at", "after", "before", "because",
} | set(_ROLE_TITLES) | set(_PLURAL_TITLES) | _POLITE_TITLES
_NOT_PERSON_ENTITIES = {
    "GPE", "LOC", "FAC", "ORG", "NORP", "DATE", "TIME", "EVENT", "LAW", "LANGUAGE", "PRODUCT",
    "WORK_OF_ART", "MONEY", "CARDINAL", "ORDINAL", "QUANTITY", "PERCENT",
}

_KNOWN_FIRST = MALE_FIRST_NAMES | FEMALE_FIRST_NAMES
_HUMAN_ACTS = {
    "say", "tell", "ask", "yell", "shout", "scream", "laugh", "cry", "walk", "run", "step", "sit",
    "stand", "hit", "push", "grab", "kick", "punch", "hold", "pull", "throw", "smile", "nod", "come",
    "arrive", "leave", "drive", "see", "hear", "watch", "help", "apologize", "apologise", "threaten",
    "hug", "kiss", "slap", "touch", "hand", "whisper", "wave", "reply", "answer", "admit", "call",
    "pick", "open", "close", "look", "turn", "fall", "bring", "live", "know", "want", "think",
}
_AIMED_AT_HUMANS = {"yell", "shout", "scream", "laugh", "smile", "talk", "speak", "listen", "apologize"}
_DONE_TO_HUMANS = {"tell", "ask", "push", "grab", "kick", "punch", "hit", "help", "arrest", "marry", "meet", "thank"}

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


@dataclass
class CleanText:
    """A narrative without identifiers, and how to label what replaced them."""

    text: str                                # What the pipeline works on
    labelled: str                            # The same narrative as a reader sees it
    _label: Callable[[str], str]

    def finish(self, result: TransformResult) -> TransformResult:
        """Turn stand-ins into labels in every part of the result."""
        finished = _relabel(result, self._label, self.text)
        finished.cleaned_input = self.labelled
        finished.diagnostics.append(Diagnostic(
            id="clean_report", level=DiagnosticLevel.INFO, code="CLEAN_REPORT",
            message=NOTICE.replace("\n", " "), source="clean_report",
        ))
        if finished.rendered_text:
            finished.rendered_text = f"{NOTICE}\n\n{finished.rendered_text}"
        return finished


def clean_text(text: str) -> CleanText:
    """Take every identifier out of ``text``."""
    text = re.sub(r"\b([Oo]fficer|[Dd]eputy|[Tt]rooper) #(?=\d)", r"\1 ", text)
    text, numbers = _replace_numbers(text)
    doc = get_nlp()(text)
    mentions = _find_names(doc)
    people = _group(text, mentions)
    _assign(people, text)

    owners: dict[str, list[_Person]] = {}
    for person in people:
        for word in person.words:
            owners.setdefault(word, []).append(person)

    spans = _all_mentions(doc, mentions, owners)
    out, position = [], 0
    for start, end in spans:
        words = _words(text[start:end])
        candidates = [p for p in owners[words[-1]] if set(words) <= p.words] or owners[words[-1]]
        # "Marsh" with two Marshes: say so rather than choose one
        person = _narrow(candidates, _title_before(text, start))
        out += [text[position:start], _stand_in(person, words)]
        position = end
    out.append(text[position:])
    stand_in = "".join(out)

    label = _labeller(people, numbers)
    return CleanText(text=stand_in, labelled=label(stand_in), _label=label)


def _words(name: str) -> list[str]:
    """The words of a name, in their usual spelling: "marcus" and "Marcus" are one name."""
    words = re.findall(r"[^\W\d_][\w'’-]*|\d+", re.sub(r"['’]s\b", "", name))
    if name.islower():
        return [w.capitalize() for w in words]
    return [w for w in words if w[0].isupper() or w.isdigit()]


def _find_names(doc: Doc) -> list[_Mention]:
    text = doc.text
    found: list[_Mention] = []

    def add(start: int, end: int, title: str | None = None, *, narrator: bool = False) -> None:
        trimmed = _trim(text, start, end, titled=title is not None)
        if trimmed and title is None and not narrator and _is_ordinary_word(doc, *trimmed):
            return
        if trimmed and not any(m.start < trimmed[1] and trimmed[0] < m.end for m in found):
            found.append(_Mention(*trimmed, title, narrator))

    for match in _NARRATOR.finditer(text):
        add(*match.span("names" if match["names"] else "full"), narrator=True)
    for pattern in (_TITLED, _NUMBERED_OFFICER):
        for match in pattern.finditer(text):
            title = match["title"].lower()
            title = {k: v.lower() for k, v in _PLURAL_TITLES.items()}.get(title, title)
            for name in re.finditer(rf"{_NAME}|\d+", match["names"]):
                start = match.start("names")
                add(start + name.start(), start + name.end(), title)
    for relation in find_relations(text):
        add(relation.start, relation.end)
    for match in _INTRODUCED.finditer(text):
        add(*match.span("names"))
    for entity in doc.ents:
        if entity.label_ == "PERSON":
            add(entity.start_char, entity.end_char)

    for token in doc:
        end = token.idx + len(token.text)
        if token.lower_ in _KNOWN_FIRST and not _in_dictionary(doc, token.lower_):
            # "marcus johnson hit me": written without capitals
            following = doc[token.i + 1] if token.i + 1 < len(doc) else None
            if (
                token.text.islower() and following is not None and following.is_alpha
                and following.text.islower() and not _in_dictionary(doc, following.lower_)
            ):
                end = following.idx + len(following.text)
            add(token.idx, end)
        elif _is_capital_mid_sentence(token):
            add(token.idx, end)
        elif token.ent_type_ in {"GPE", "ORG", "NORP", "PRODUCT"} and _acts_like_a_person(token):
            add(token.idx, end)  # The model takes many unfamiliar names for places

    # Names the model did not label: capitalized, and part of nothing else
    for run in _proper_runs(doc):
        add(run[0], run[1])
    return sorted(_widen(doc, found), key=lambda m: m.start)


def _widen(doc: Doc, found: list[_Mention]) -> list[_Mention]:
    """Once "Jamal" is known to be a name, "Jamal Price" is one too."""
    text = doc.text
    known = {w for m in found for w in _words(text[m.start : m.end])}
    for match in re.finditer(_NAME, text):
        titled = _title_before(text, match.start()) is not None
        span = _trim(text, *match.span(), titled=titled)
        if span:  # "Later Abernathy said"
            first = re.match(r"\S+", text[slice(*span)]).group()
            is_longer = len(first) < span[1] - span[0]
            if is_longer and first not in known and _is_ordinary_word(doc, span[0], span[0] + len(first)):
                span = (span[0] + len(first) + 1, span[1])
        if not span or not known & set(_words(text[slice(*span)])):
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


def _in_dictionary(doc: Doc, word: str) -> bool:
    """True for a common English word, as far as the lemmatizer's word lists know."""
    if doc.vocab[word].is_stop:
        return True
    lookups = get_nlp().get_pipe("lemmatizer").lookups
    tables = [lookups.get_table(name) for name in ("lemma_index", "lemma_exc")]
    return any(word in words for table in tables for words in table.values())


def _acts_like_a_person(token: Token) -> bool:
    if token.pos_ != "PROPN" or token.text.isupper() or _in_dictionary(token.doc, token.lower_):
        return False
    joined = [token.head] if token.dep_ == "conj" else [c for c in token.children if c.dep_ == "conj"]
    if any(t.lower_ in {"i", "me", "he", "him", "she", "her"} for t in joined):
        return True  # "Yolanda and me"
    if token.dep_ == "conj":
        token = token.head
    if token.dep_ == "nsubj" or token.head.dep_ == "conj":
        return token.head.lemma_ in _HUMAN_ACTS
    if token.dep_ in {"dobj", "dative"}:
        return token.head.lemma_ in _DONE_TO_HUMANS
    if token.dep_ != "pobj":
        return False
    return token.head.lower_ == "with" or token.head.head.lemma_ in _AIMED_AT_HUMANS


def _is_capital_mid_sentence(token: Token) -> bool:
    """"Then Will said": an everyday word with a capital, where a sentence cannot start."""
    if token.i == 0 or token.i + 1 >= len(token.doc) or not token.text.istitle():
        return False
    before, after = token.nbor(-1), token.nbor(1)
    return (
        (before.text.islower() or before.pos_ in {"ADV", "SCONJ", "CCONJ"})
        and before.pos_ not in {"DET", "ADJ", "PRON", "ADP", "NUM"}
        and token.ent_type_ not in _NOT_PERSON_ENTITIES
        and after.pos_ in {"VERB", "AUX"}
    )


def _is_ordinary_word(doc: Doc, start: int, end: int) -> bool:
    """"Watch where you are going!": a capital that only marks the start of a sentence."""
    word = doc.text[start:end]
    if " " in word or not re.search(r"(?:^|[.!?:\n\"“‘']\s*)$", doc.text[:start]):
        return False
    if re.search(rf"[a-z,] {re.escape(word)}\b", doc.text):
        return False
    rest = re.split(r"(?<=[.!?])\s", doc.text[start:], maxsplit=1)[0]
    if not _in_dictionary(doc, word.lower()):
        return False
    return get_nlp()(rest[:1].lower() + rest[1:])[0].pos_ not in {"PROPN", "NOUN", "X"}


def _proper_runs(doc: Doc) -> Iterator[tuple[int, int]]:
    run: list[Any] = []
    for token in [*doc, None]:
        is_name = (
            token is not None and token.pos_ == "PROPN" and token.text[:1].isupper()
            and not token.text.isupper() and token.ent_type_ not in _NOT_PERSON_ENTITIES
        )
        if is_name:
            run.append(token)
        elif run:
            yield run[0].idx, run[-1].idx + len(run[-1].text)
            run = []


def _trim(text: str, start: int, end: int, *, titled: bool = False) -> tuple[int, int] | None:
    """The part of ``text[start:end]`` that is a person's name, if any."""
    # Read the whole capitalized phrase: "Mary" in "St. Mary's Hospital" is no person
    after = re.match(rf"(?:['’]s)?(?:[ ]{_WORD})*", text[end:])
    phrase = (text[start:end] + (after.group() if after else "")).lower()
    if titled and " " not in text[start:end]:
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
    doc: Doc, mentions: list[_Mention], owners: dict[str, list[_Person]]
) -> list[tuple[int, int]]:
    """Every place that names someone, also where only the first pass knew the name."""
    text = doc.text
    spans = [(m.start, m.end) for m in mentions]
    known = "|".join(re.escape(w) for w in sorted(owners, key=len, reverse=True))
    if known:
        for match in re.finditer(rf"\b(?:{known})(?:[ ](?:{known}))*\b", text):
            if not any(s < match.end() and match.start() < e for s, e in spans) and _trim(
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

    return visit(result, text)
