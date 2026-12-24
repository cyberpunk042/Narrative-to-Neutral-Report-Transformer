"""What a clause says besides its verb: who the subject is, and what completes the verb."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ntnrt.nlp.voice import passive_auxiliaries

if TYPE_CHECKING:
    from spacy.tokens import Token

# "walked over", "came home"; not "quickly", "then" or "also"
_PLACE_ADVERBS = {
    "ahead", "around", "aside", "away", "back", "backwards", "closer", "down",
    "downstairs", "forward", "home", "in", "indoors", "inside", "off", "on", "out",
    "outdoors", "outside", "over", "past", "through", "up", "upstairs",
}
# "like a maniac", "without warning": how it seemed, not what happened
_NOT_A_COMPLEMENT = {"as", "because", "despite", "like", "without"}
_COURTESY_TITLES = {"mr", "mr.", "mrs", "mrs.", "ms", "ms.", "miss", "dr", "dr."}


def _join(tokens: list[Token]) -> str:
    ordered = sorted(tokens, key=lambda t: t.i)
    return "".join(t.text_with_ws if t.i + 1 == n.i else t.text + " "
                   for t, n in zip(ordered, ordered[1:], strict=False)) + ordered[-1].text


def _without_clauses(token: Token) -> list[Token]:
    """The subtree, minus relative clauses ("the man who ...", "a van driven by ...")."""
    kept = [token]
    for child in token.children:
        if child.dep_ not in {"relcl", "acl", "advcl", "ccomp"}:
            kept += _without_clauses(child)
    return kept


def _trim(tokens: list[Token]) -> list[Token]:
    """Without the punctuation at the end."""
    ordered = sorted(tokens, key=lambda t: t.i)
    while len(ordered) > 1 and ordered[-1].is_punct:
        ordered.pop()
    return ordered


def core_tokens(token: Token) -> list[Token]:
    """The words of the phrase under ``token`` without its relative clauses."""
    return _trim(_without_clauses(token))


def core_text(token: Token) -> str:
    """The phrase under ``token`` without its relative clauses."""
    return _join(core_tokens(token))


def _own_name(noun: Token) -> list[Token]:
    return [c for c in noun.children if c.dep_ in {"compound", "flat", "nmod"} and c.i < noun.i]


def _stated_name(noun: Token) -> Token | None:
    """Crane in "my landlord, Victor Crane" and "a man, a tenant named Victor Crane"."""
    for child in noun.children:
        if child.dep_ == "appos":
            return child if child.pos_ == "PROPN" else _stated_name(child)
        if child.dep_ == "acl" and child.lower_ in {"named", "called"}:
            for name in child.children:
                if name.dep_ in {"oprd", "dobj", "attr"} and name.pos_ == "PROPN":
                    return name
    return None


def noun_phrase(noun: Token) -> str:
    """
    The person or thing ``noun`` stands for, in words that name only that.

    "My landlord, Mr. Victor Crane," and "a woman named Victoria Crane" are the
    name. "A white van driven by Victor Crane" is "A white van", not the driver.
    """
    if noun.pos_ == "PROPN":
        apposed = {t.i for c in noun.children if c.dep_ == "appos" for t in c.subtree}
        return _join(_trim([t for t in _without_clauses(noun) if t.i not in apposed]))
    name = _stated_name(noun)
    if name is not None:
        return _join([t for t in [*_own_name(name), name] if t.lower_ not in _COURTESY_TITLES])
    return core_text(noun)


def is_called_person(token: Token) -> bool:
    """
    The doctor in "The manager called a doctor".

    The parser sometimes reads it like "called me a liar". It needs somebody who
    is called that, and here there is nobody.
    """
    verb = token.head
    return (
        token.dep_ == "oprd" and token.pos_ == "NOUN" and verb.lemma_ == "call"
        and not passive_auxiliaries(verb) and token.i > verb.i
        and not any(c.dep_ in {"dobj", "dative", "ccomp"} for c in verb.children)
    )


def direct_object(verb: Token) -> Token | None:
    """The noun the action is done to; also in "I called Kevin", read as a naming."""
    for child in verb.children:
        if child.dep_ == "dobj":
            return child
    for child in verb.rights:
        if child.dep_ == "oprd" and not passive_auxiliaries(verb) and (
            child.pos_ == "PROPN" or is_called_person(child)
        ):
            return child
    return None


def verb_complement(verb: Token) -> str | None:
    """
    What completes a verb that has no object: "over", "home with a bruise",
    "up to my window", "paying rent in March". None if nothing does.

    Without it "I stopped paying rent" shrinks to "Reporter stopped".
    """
    for child in verb.rights:
        if child.dep_ == "xcomp" and child.tag_ == "VBG":
            return core_text(child)

    tokens: list[Token] = []
    prepositions = 0
    for child in verb.rights:
        if child.dep_ in {"prt", "advmod"} and child.lower_ in _PLACE_ADVERBS:
            tokens += _without_clauses(child)
        elif child.dep_ == "prep" and child.lower_ not in _NOT_A_COMPLEMENT and not prepositions:
            tokens += _without_clauses(child)
            prepositions += 1
    return _join(tokens) if tokens else None


def is_job_title_misparse(verb: Token) -> bool:
    """
    "I am cleaning lady": a job without its article, read as an action.

    A bare singular noun after a present "am/is/are ...ing" is too ambiguous to
    report as something that happened.
    """
    if verb.tag_ != "VBG":
        return False
    if not any(c.dep_ == "aux" and c.lower_ in {"am", "'m", "is", "'s", "are", "'re"}
               for c in verb.children):
        return False
    return any(
        c.dep_ == "dobj" and c.tag_ == "NN" and not any(True for _ in c.lefts)
        for c in verb.children
    )
