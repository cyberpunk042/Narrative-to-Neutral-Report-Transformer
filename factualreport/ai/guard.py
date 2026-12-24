"""
Does an AI model's version of the report still say what the rules' report says?

The model's version replaces the report, so the model must not be trusted with
facts. This compares the two versions sentence by sentence and lists what does
not match. Anything on the list means: show the rules' report instead.

    draft       Reporter did not hit Officer Smith.
    completion  Reporter hit Officer Smith.          -> a denial is gone
    completion  Officer Smith hit Reporter.          -> nobody said that
    completion  Reporter had a knife.                -> "knife" is new

What it compares:

- words: a completion may use the draft's words and a short list of neutral
  reporting words (``NEUTRAL_WORDS``), nothing else
- acts: who did it, to whom, and whether it is asserted, denied, uncertain or
  somebody else's claim
- denials, numbers and quotations: all must survive as they are

It prefers rejecting a good version to accepting a wrong one: a rejection only
costs smoother wording. It depends on the parse of a small model, so it is a
guard and not a proof.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ntnrt.nlp.factuality import Factuality, assess_own_clause, is_quoted
from ntnrt.nlp.spacy_loader import get_nlp

if TYPE_CHECKING:
    from spacy.tokens import Doc, Token

# Words a completion may add. They say how something is told, not what happened.
_REPORTING = {
    "state", "report", "say", "describe", "characterize", "characterise", "assert", "perceive",
    "indicate", "recount", "recall", "note", "believe", "claim", "allege", "express", "attribute", "deny",
}
# An act in plainer words: "grabbed" -> "took hold of". Who did it is still checked.
_PLAIN_ACTS = {"take", "make", "speak", "use"}
NEUTRAL_WORDS = frozenset(_REPORTING | _PLAIN_ACTS | {
    "hold", "contact", "physical", "loudly", "voice",
    "account", "statement", "narrative", "description", "perception", "opinion", "belief", "view",
    "wording", "word", "draft", "rule", "reviewer", "reporter", "ai", "finish", "denial", "assertion",
    "action", "conduct", "behavior", "behaviour", "manner", "interaction", "incident", "event",
    "person", "individual", "anyone", "unclear", "uncertain", "unknown", "unspecified", "incomplete",
    "neutral", "whether", "also", "as", "so", "there", "here", "when", "where", "how", "why", "however",
})

# Losing one of these changes what the narrator says or admits
_QUALIFIERS = {
    "without", "nobody", "nothing", "none", "neither",
    "accidentally", "unintentionally", "inadvertently", "mistakenly", "involuntarily",
    "almost", "nearly", "barely", "hardly", "maybe", "perhaps", "possibly", "probably", "allegedly",
}
_NEGATORS = {"not", "never", "no", "without", "cannot"}
_SPEAKS = _REPORTING | {"tell", "yell", "shout", "answer", "reply", "explain", "admit", "insist"}
_REPORTER = "reporter"
_FIRST_PERSON = {"i", "me", "my", "myself", "mine", "reporter"}
_PRONOUNS = {
    "he", "him", "his", "himself", "she", "her", "hers", "herself", "they", "them", "their", "theirs",
    "themselves", "it", "its", "who", "whom", "whose", "which", "that", "this", "these", "those",
    "anyone", "anybody", "person", "individual",
}
_PERCEPTION = {"see", "watch", "notice", "witness", "observe", "feel", "hear"}
_OPINION = {"think", "believe", "suppose", "guess", "imagine", "perceive", "feel"}
_IT_HAPPENED = {"start", "begin", "continue", "keep", "proceed", "manage", "make", "let", "come", "go", "help"}
_CONTENT = {"NOUN", "PROPN", "VERB", "ADJ", "ADV", "NUM"}
_SUBJECTS = {"nsubj", "nsubjpass"}

_RULE_LINE = re.compile(r"^\s*[═─━]{3,}\s*$")
_BULLET = re.compile(r"^[\s│┌└├─•▪❌📊*|\-]+|^\s*\d+[.)]\s+")
_NOTE = ("ℹ", "⚠")
_LAYOUT = re.compile(r"\(Day [+-]?\d+\)|^\W*\[[^\]]*\]\s*$|^\W*Timeline: \d+ event")
_BARE_REPORTER = re.compile(r"(?<!the )(?<!The )\bReporter\b")
_QUOTE = re.compile(r'"([^"]+)"|“([^”]+)”')
_NUMBER = re.compile(r"\d+")
_SHOWN = 80
_THIRD_PERSON = [
    (re.compile(pattern), word) for pattern, word in (
        (r"\bI am\b", "Reporter is"), (r"\b(?:I|me|myself)\b", "Reporter"), (r"\b[Mm]y\b", "Reporter's"),
    )
]


@dataclass(frozen=True)
class _Act:
    """One verb: who, what, to whom, and how sure the report is about it."""

    verb: str
    actor: str | None          # A name, "reporter", a pronoun as "~he", or None if nobody is named
    target: str | None
    people: frozenset[str]     # Names (and the reporter) the act involves, besides the actor
    kind: str                  # yes, no, maybe, other-yes, other-no
    text: str
    anyone: bool = False       # "he" or "they" after "Reporter states that" can be the reporter


def why_not(draft: str, completion: str) -> list[str]:
    """Why a model's version must not be used, one line each. Empty: it may be used."""
    if not _content_preserved(draft, completion):
        return ["parts of the report are missing"]
    return completion_problems(draft, completion)


def completion_problems(draft: str, completion: str) -> list[str]:
    """What the completion changed that it may not change. Empty: it may be shown."""
    headers = _headers(draft)
    before = _lines(draft, headers)
    # The model may drop notes and layout, but not write its own: they are read like any line
    after = _lines(completion, headers, {_plain(line) for line in draft.splitlines()})
    whole = _whole(before)
    known_lines = {_plain(line) for line in before}
    known_sentences = {_plain(s) for line in whole for s in _sentences(line)}
    new_sentences = [
        s for line in after if _plain(line) not in known_lines
        for s in _sentences(line) if _plain(s) not in known_sentences
    ]

    problems = [f'added: "{word}"' for word in _new_words(draft, new_sentences)]
    problems += [f'number changed or missing: "{n}"' for n in _missing_numbers(before, after)]
    problems += _changed_quotes(draft, new_sentences)
    problems += _lost_qualifiers(before, after)

    told = [act for line in whole for reading in _readings(line) for act in _acts(reading)]
    kept = [act for line in after for act in _acts(line)]
    problems += _flipped_sentences(known_sentences, new_sentences)
    problems += _lost_denials([act for line in whole for act in _acts(line)], kept)
    problems += [
        f'not in the report: "{act.text}"'
        for sentence in new_sentences for act in _acts(sentence) if not _is_told(act, told)
    ]
    return list(dict.fromkeys(problems))


def note_is_supported(draft: str, quote: str, suggestion: str) -> bool:
    """Does a note from the model quote the report correctly and suggest nothing new?"""
    if quote and f" {_plain(quote)} " not in f" {_plain(draft)} ":
        return False
    return not _new_words(draft, [suggestion])


# =============================================================================
# Text
# =============================================================================

def _headers(draft: str) -> set[str]:
    """Section titles: the lines that stand on a drawn rule."""
    lines = draft.splitlines()
    return {
        _plain(line) for line, below in zip(lines, lines[1:], strict=False)
        if line.strip() and _RULE_LINE.match(below) and line.upper() == line
    }


def _lines(text: str, headers: set[str], known: set[str] | None = None) -> list[str]:
    """The lines that say something. ``known``: skip notes and layout only if they are among these."""
    kept = []
    for line in text.splitlines():
        plain = _plain(line)
        decoration = line.lstrip().startswith(_NOTE) or _LAYOUT.search(line)
        if _RULE_LINE.match(line) or plain in headers or decoration and (known is None or plain in known):
            continue
        line = _BULLET.sub("", line).strip()
        if line:
            kept.append(line)
    return kept


def _whole(lines: list[str]) -> list[str]:
    """
    Without the lines that only repeat part of another one.

    The timeline lists "I was being laid off" on its own; the narrative says
    "He told me I was being laid off". Only the second says who claims it.
    """
    plain = [f" {_plain(line)} " for line in lines]
    longest = sorted(set(plain), key=len, reverse=True)
    whole = {p for i, p in enumerate(longest) if not any(p in other for other in longest[:i])}
    return [line for line, p in zip(lines, plain, strict=True) if p in whole]


def _readings(line: str) -> list[str]:
    """
    The line, its sentences, and the usual rewrites of them.

    The parser can read "I was shocked" and "Reporter states that I was shocked"
    differently. Reading the original in both forms keeps that from looking like a change.
    """
    sentences = _sentences(line)
    third = [_third_person(s) for s in sentences]
    return [line, *sentences, *third, *(f"The reporter states that {s}" for s in (*sentences, *third))]


def _third_person(sentence: str) -> str:
    for pattern, word in _THIRD_PERSON:
        sentence = pattern.sub(word, sentence)
    return sentence


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+(?:['’]\w+)?", text.replace("’", "'").lower()))


def _parse(text: str) -> Doc:
    # Without an article the parser reads "Reporter states he left" as a noun phrase
    doc: Doc = get_nlp()(_BARE_REPORTER.sub("the reporter", text))
    return doc


def _sentences(line: str) -> list[str]:
    return [sent.text for sent in get_nlp()(line).sents]


def _shape(token: Token) -> str:
    """Noun-like, verb-like or other: "my arm" does not make "he was armed" known."""
    if token.pos_ in {"VERB", "AUX"}:
        return "verb"
    return "noun" if token.pos_ in {"NOUN", "PROPN"} else token.pos_


def _new_words(draft: str, sentences: list[str]) -> list[str]:
    known: set[str] = set()
    lemmas: set[tuple[str, str]] = set()
    for line in draft.splitlines():
        for token in _parse(_BULLET.sub("", line)):
            known.add(token.lower_)
            lemmas.add((token.lemma_.lower(), _shape(token)))
    verbs = {lemma for lemma, shape in lemmas if shape == "verb"}

    new = []
    for sentence in sentences:
        for token in _parse(sentence):
            word, lemma = token.lower_, token.lemma_.lower()
            if token.pos_ not in _CONTENT or not any(c.isalnum() for c in word):
                continue
            if word in known or word in NEUTRAL_WORDS or lemma in NEUTRAL_WORDS or (lemma, _shape(token)) in lemmas:
                continue
            if _verb_forms(word) & verbs:
                continue  # "He intimidated me" -> "characterizes the stop as intimidating"
            new.append(token.text)
    return new


def _verb_forms(word: str) -> set[str]:
    for ending in ("ing", "ed"):
        if word.endswith(ending) and len(word) > len(ending) + 2:
            stem = word[: -len(ending)]
            return {stem, stem + "e"} | ({stem[:-1]} if stem[-1] == stem[-2] else set())
    return set()


def _missing_numbers(before: list[str], after: list[str]) -> list[str]:
    there = set(_NUMBER.findall(" ".join(after)))
    return [n for n in dict.fromkeys(_NUMBER.findall(" ".join(before))) if n not in there]


def _changed_quotes(draft: str, sentences: list[str]) -> list[str]:
    known = f" {_plain(draft)} "
    quotes = [a or b for s in sentences for a, b in _QUOTE.findall(s)]
    return [f'quotation changed: "{q[:_SHOWN]}"' for q in quotes if _plain(q) and f" {_plain(q)} " not in known]


def _lost_qualifiers(before: list[str], after: list[str]) -> list[str]:
    there = set(_plain(" ".join(after)).split())
    needed = set(_plain(" ".join(before)).split()) & _QUALIFIERS
    return [f'missing: "{word}"' for word in sorted(needed - there)]


# =============================================================================
# Acts
# =============================================================================

def _acts(text: str) -> Iterator[_Act]:
    for verb in _parse(text):
        if verb.pos_ not in {"VERB", "AUX"} or verb.dep_ in {"aux", "auxpass"} or is_quoted(verb):
            continue
        actor, target = _actor(verb), _target(verb)
        name = _name(actor)
        inside = [t for t in verb.subtree if _clause_of(t).i == verb.i]
        yield _Act(
            verb=verb.lemma_.lower(),
            actor=name,
            target=None if (whom := _name(target)) and whom.startswith("~") else whom,
            people=frozenset(n for t in inside if (n := _person(t)) and n != name),
            kind=_kind(verb),
            text=_shown(verb, actor),
            anyone=name in {"~they", "~he", "~she"} and any(t.lower_ == "reporter" and t.i < verb.i for t in verb.sent),
        )


def _shown(verb: Token, actor: Token | None) -> str:
    words = [t for t in verb.sent if t.i >= min(verb.left_edge.i, actor.left_edge.i if actor else verb.i)]
    return verb.doc[words[0].i : verb.right_edge.i + 1].text[:_SHOWN]


def _clause_of(token: Token) -> Token:
    current = token
    while current.head.i != current.i and (
        current.pos_ not in {"VERB", "AUX"} or current.dep_ in {"aux", "auxpass"}
    ):
        current = current.head
    return current


def _child(verb: Token, *deps: str) -> Token | None:
    return next((c for c in verb.children if c.dep_ in deps), None)


def _actor(verb: Token) -> Token | None:
    if _child(verb, "nsubjpass") is not None or _child(verb, "auxpass") is not None:
        by = _child(verb, "agent")
        return _child(by, "pobj") if by is not None else None
    subject = _child(verb, "nsubj")
    if subject is not None:
        if subject.lower_ in {"who", "which", "that"} and verb.dep_ == "relcl":
            return verb.head
        return subject
    if verb.dep_ == "conj" and verb.head.pos_ in {"VERB", "AUX"}:
        return _actor(verb.head)
    if verb.dep_ == "xcomp":
        return _child(verb.head, "dobj") or _actor(verb.head)
    if verb.dep_ in {"pcomp", "advcl"} and verb.tag_ == "VBG":
        above = _clause_of(verb.head)
        if verb.head.lower_ == "as":  # "characterizes the officer as intimidating"
            return _child(above, "dobj")
        return _actor(above) if above.i != verb.i and above.pos_ in {"VERB", "AUX"} else None
    return None


def _target(verb: Token) -> Token | None:
    passive = _child(verb, "nsubjpass")
    return passive if passive is not None else _child(verb, "dobj", "attr", "acomp", "dative")


def _name(token: Token | None) -> str | None:
    if token is None:
        return None
    if token.lower_ in _PRONOUNS:
        return f"~{token.lower_}"
    return _REPORTER if token.lower_ in _FIRST_PERSON else token.lemma_.lower()


def _person(token: Token) -> str | None:
    if token.lower_ in _FIRST_PERSON:
        return _REPORTER
    is_last = token.dep_ != "compound"  # "Greg Hanson" is Hanson
    return token.lemma_.lower() if token.pos_ == "PROPN" and is_last else None


def _kind(verb: Token) -> str:
    """How the report commits to this act, and whether somebody else says it."""
    own = assess_own_clause(verb).value
    if own is Factuality.REPORTED:
        return "other-yes"
    kind = {Factuality.ASSERTED: "yes", Factuality.DENIED: "no"}.get(own, "maybe")
    if kind == "maybe" and _child(verb, "neg") is not None:
        kind = "no"  # "I could not stop"
    current = verb
    while current.head.i != current.i:
        head, dep = current.head, current.dep_
        lemma = head.lemma_.lower()
        if dep in {"ccomp", "xcomp"} and head.pos_ in {"VERB", "AUX", "ADJ"}:
            speaker = _name(_actor(head))
            if lemma == "deny":
                kind = {"yes": "no", "no": "yes"}.get(kind, kind)
            if dep == "xcomp" and lemma != "deny":
                infinitive = any(c.tag_ == "TO" for c in current.children)
                if infinitive and lemma not in _IT_HAPPENED and kind == "yes":
                    kind = "maybe"
            elif lemma not in _PERCEPTION and lemma not in _IT_HAPPENED:
                if speaker not in {_REPORTER, None} and not kind.startswith("other"):
                    return kind if kind == "maybe" else f"other-{kind}"
                if lemma in _OPINION or assess_own_clause(head).value is not Factuality.ASSERTED:
                    kind = "maybe"
        elif dep == "pcomp":
            if head.lower_ == "without":
                kind = "no"
            elif head.lower_ in {"from", "of", "instead", "for", "as"} and kind == "yes":
                kind = "maybe"  # "accused me of hitting him"
        elif dep in {"advcl", "acl"} and kind == "yes" and any(c.tag_ == "TO" for c in current.children):
            kind = "maybe"
        current = head
    return kind


# A completion may be less sure than the report, never more
_ALLOWED_FROM = {
    "yes": {"yes"},
    "no": {"no"},
    "maybe": {"yes", "maybe"},
    "other-yes": {"other-yes"},
    "other-no": {"other-no"},
}


def _is_told(act: _Act, told: list[_Act]) -> bool:
    """Does the rules' report say this act, with these people, this surely?"""
    if act.verb in _REPORTING and act.actor in {_REPORTER, "~they", None}:
        return True  # "Reporter states that ...": what follows is its own act
    if act.verb in _REPORTING and act.verb != "deny":
        same = [t for t in told if t.verb in _SPEAKS]  # "said" -> "stated"
    elif act.verb in _PLAIN_ACTS and not any(t.verb == act.verb for t in told):
        same = told
    else:
        same = [t for t in told if t.verb == act.verb]
        if not same and act.verb in NEUTRAL_WORDS:
            return True
    if act.actor and act.actor.startswith("~") and not act.anyone and any(t.actor == act.actor for t in same):
        same_actor = [t for t in same if t.actor == act.actor]
    else:
        same_actor = [t for t in same if _may_be(act, t.actor)]
    named = act.actor is not None and not act.actor.startswith("~")
    return any(
        act.people <= t.people | (set() if named else {t.actor})
        and (same is told or act.target is None or act.target in {t.target, *t.people})
        and t.kind in _ALLOWED_FROM[act.kind]
        for t in same_actor
    )


def _may_be(act: _Act, told: str | None) -> bool:
    """Can the completion's actor stand for the report's? "He" for Smith, but not Smith for "he"."""
    if act.actor is None or act.anyone:
        return True
    if act.actor.startswith("~"):
        return told != _REPORTER
    return act.actor == told


def _flipped_sentences(known: set[str], sentences: list[str]) -> list[str]:
    """The same words with a "not" more or less, also where the grammar is too broken to parse."""
    def split(plain: str) -> tuple[str, frozenset[str]]:
        words = [w for word in plain.split() for w in ((word[:-3], "not") if word.endswith("n't") else (word,))]
        return " ".join(w for w in words if w not in _NEGATORS), frozenset(w for w in words if w in _NEGATORS)

    originals: dict[str, set[frozenset[str]]] = {}
    for plain in known:
        rest, negators = split(plain)
        originals.setdefault(rest, set()).add(negators)
    return [
        f'denial changed or missing: "{s.strip()[:_SHOWN]}"' for s in sentences
        for rest, negators in [split(_plain(s))] if rest in originals and negators not in originals[rest]
    ]


def _lost_denials(told: list[_Act], kept: list[_Act]) -> list[str]:
    return [
        f'denial changed or missing: "{act.text}"'
        for act in told if act.kind == "no" and not any(
            k.verb == act.verb and k.kind == "no" and (act.actor is None or _may_be(k, act.actor)) for k in kept
        )
    ]


_FACT_TOKEN = re.compile(r"[A-Za-z0-9]+")
_STOPWORDS = {
    "the", "and", "was", "were", "is", "are", "this", "that", "with", "from",
    "report", "reports", "reporter", "neutralized", "account", "summary",
    "observed", "events", "strict", "camera", "friendly", "fully",
    "normalized", "actor", "entity", "class", "action", "object", "no",
    "pronouns", "quotes", "fragments", "denials", "stated", "own", "words",
    "not", "verified", "about", "narrative", "excerpts", "unnormalized",
    "did", "does", "happen", "happened", "says", "said", "him", "her", "them",
    "what", "who", "when", "where", "why", "how", "will", "would", "could",
    "should", "has", "have", "had", "been", "being", "wasn", "didn", "does",
    "listed", "by", "rejection", "reason", "reconstructed", "timeline", "in",
    "order", "tells", "them", "day", "heading", "holds", "until", "names",
    "another", "days", "machine", "generated", "neutralization", "review",
    "for", "accuracy", "raw", "auto", "incident", "participants", "reference",
    "data", "location", "officer", "identification", "badge", "unknown",
    "these", "couldnt", "be", "as", "of", "to", "it", "its", "on", "at", "an",
}


# Section headers of the rendered report. The words inside them are
# boilerplate, not facts: the model may legitimately drop or reword them,
# so they must not count toward content preservation.
_HEADER_LINE = re.compile(
    r"^\s*[═─━│└┌📊ℹ⚠❌•\-=−]*\s*"
    r"(NEUTRALIZED REPORT|PARTIES|INCIDENT PARTICIPANTS|REFERENCE DATA|"
    r"INCIDENT LOCATION|OFFICER IDENTIFICATION|ACCOUNT SUMMARY|"
    r"OBSERVED EVENTS|DENIALS|SAID WITH A RESERVATION|NARRATIVE EXCERPTS|REPORTER INFERENCES|"
    r"EVENTS \(ACTOR UNRESOLVED\)|RECONSTRUCTED TIMELINE|INCIDENT DAY|"
    r"RAW NEUTRALIZED NARRATIVE|ABOUT REPORTER|Timeline:)\s*$",
    re.IGNORECASE,
)


def _content_preserved(draft: str, completion: str) -> bool:
    """Every meaningful word of the draft must survive in the completion.

    The rules forbid the model from dropping content; this enforces it in
    code. Section-header boilerplate is excluded (the model may drop or
    reword the chrome); everything else must survive. A completion that
    loses facts fails.
    """
    def tokens(text: str) -> set[str]:
        out: set[str] = set()
        for line in text.splitlines():
            if _HEADER_LINE.match(line):
                continue
            # ℹ️/⚠️ lines are the renderer's explanatory notes, not facts;
            # the model may legitimately omit or reword them.
            if line.lstrip().startswith(("ℹ️", "⚠️", "❌")):
                continue
            out.update(
                t.lower() for t in _FACT_TOKEN.findall(line)
                if len(t) > 2 and t.lower() not in _STOPWORDS
            )
        return out

    draft_tokens = tokens(draft)
    if not draft_tokens:
        return True
    completion_tokens = tokens(completion)
    missing = draft_tokens - completion_tokens
    # Allow a small loss margin (a token or two lost to rephrasing)
    return len(missing) <= max(1, len(draft_tokens) // 20)
