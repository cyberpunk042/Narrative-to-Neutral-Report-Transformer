"""
Who is meant, settled once for the whole narrative.

The report, the events in the data and the reference chains all ask here. Before,
each had its own rule for "he", and the data named somebody where the report did not.

The rule itself is `ReferentTracker`: a pronoun stands for a person only if the
narrative leaves exactly one.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ntnrt.ir.people import People, Unnamed
from ntnrt.nlp.factuality import assess_factuality, is_quoted
from ntnrt.nlp.observed_events import is_told_event, prepare
from ntnrt.nlp.referents import PERSON_NOUNS, ReferentTracker, role_word
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from spacy.tokens import Token

    from ntnrt.core.context import TransformContext

THE_OFFICERS = "the officers"
_SPEAKS = {"say", "tell", "ask", "shout", "yell", "scream", "order", "explain", "reply", "answer", "warn", "threaten"}


def settle(ctx: TransformContext) -> People:
    """The people of this narrative, read once."""
    if len(ctx.people.starts) != len(ctx.segments):
        ctx.people = who_is_meant([s.text for s in ctx.segments], [e.label for e in ctx.entities if e.label])
    return ctx.people


def who_is_meant(sentences: list[str], names: list[str]) -> People:
    """Read the narrative once, in order, and settle every person in it."""
    result = People()
    position = 0
    for sentence in sentences:
        result.starts.append(position)
        position += len(sentence) + 1

    doc, original = prepare(" ".join(sentences))
    # "XXXX" stands for anybody
    referents = ReferentTracker([n for n in names if not re.search(r"X{2,}", n)])
    seen: dict[str, Unnamed] = {}
    for sent in doc.sents:
        here: dict[int, str | None] = {}
        for token in sent:
            person = _person(token, referents)
            if person == "":
                continue
            here[token.i] = result.meant[original(token.idx)] = person
            if person is None and len(people := referents.open.get(token.i, [])) > 1:
                result.open[original(token.idx)] = people
            if person and token.pos_ == "NOUN" and token.lemma_.lower() in PERSON_NOUNS:
                _describe(token, person, referents, seen, original(token.idx))
        for verb in sent:
            if verb.pos_ == "VERB" and (is_told_event(verb) or _speaks(verb)):
                who = passive_agent(verb) if passive_auxiliaries(verb) else subject(verb)
                label = here.get(who.i) if who is not None else None
                if label in seen:
                    seen[label].acts = True
        referents.finish_sentence(sent)
    result.unnamed = {label: person for label, person in seen.items() if person.acts}
    return result


def _speaks(verb: Token) -> bool:
    return verb.lemma_.lower() in _SPEAKS and assess_factuality(verb).is_asserted


def _person(token: Token, referents: ReferentTracker) -> str | None:
    if token.lower_ in {"he", "him", "she", "her", "his"} and token.pos_ == "PRON":
        return "" if is_quoted(token) else referents.resolve_singular(token)
    if token.lower_ in {"they", "them"}:
        return THE_OFFICERS if not is_quoted(token) and referents.resolve_plural(token) else None
    if token.lower_ == "who" and token.head.dep_ == "relcl":
        return referents.person_at(token.head.head)  # "Constable Reid, who said ..."
    return referents.person_at(token)


def _describe(noun: Token, label: str, referents: ReferentTracker, seen: dict[str, Unnamed], at: int) -> None:
    """What the narrative says about "the guard" at this place."""
    before = [c for c in noun.lefts if c.dep_ in {"det", "poss"}]
    if not before or not (label[0].islower() or label.startswith("Reporter's ")):
        return
    person = seen.setdefault(label, Unnamed(label, role_word(noun).lower(), at))
    person.introduced |= any(c.dep_ == "poss" or c.lower_ in {"a", "an"} for c in before)
    for owner in before:
        if owner.dep_ == "poss" and owner.lower_ != "my" and person.owner is None:
            person.owner = referents.owner_of(owner)


_BADGE = r"(?:badge|shield)(?:[ ](?:number|no\.?|num\.?|id))?[ ]?(?:is[ ]|was[ ])?#?[ ]?"


def owner_of_badge(badge: str, text: str, names: list[str], people: People | None = None) -> str | None:
    """
    Whose badge it is, if the narrative says so.

    "Officer Marsh, badge 4471", "Marsh (#4471)", "badge 4471, Officer Marsh" or
    "Marsh's badge number was 4471".
    """
    number = rf"{re.escape(badge)}(?!\w)"
    title = r"(?:[A-Z][a-z]+\.?[ ])?"
    # Only what stands around the number: to search a long text once for each name takes long
    around = "\n\n".join(
        text[max(0, m.start() - 200) : m.end() + 200] for m in re.finditer(re.escape(badge), text, re.IGNORECASE)
    )
    owners = {
        name for name in names for words in {name, name.split()[-1]}
        if re.search(
            rf"\b{re.escape(words)}(?:['’]s)?[ ]?,?[ ]?\(?(?:{_BADGE}|#[ ]?){number}"
            rf"|\b{_BADGE}{number},?[ ](?:(?:is|was|belongs to|belonged to)[ ])?{title}(?:\w+[ ])?{re.escape(words)}\b",
            around, re.IGNORECASE if words == name else 0,
        )
    }
    if not owners and people:
        for match in re.finditer(rf"\b([Hh]is|[Hh]er)[ ](?i:{_BADGE}){number}", text):
            if person := people.meant.get(match.start()):
                owners.add(person)
    return owners.pop() if len(owners) == 1 else None
