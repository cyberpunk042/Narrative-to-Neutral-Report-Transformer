"""
Observed events: what the narrator says somebody visibly did, one clause at a time.

A sentence is built from the clause itself: the actor, the verb in the tense it
was told in, whom or what it was done to, where, and the details that can be kept
whole: when, with what, for what, without what. Whatever cannot be stated
without a guess is left out. The narrative always has the full wording.

Left out on purpose:
- what did not happen or is not asserted ("almost hit", "he said she hit him")
- speech (the quotes section), thoughts and feelings, accusations
- an actor or object nobody could name ("he" with two men in the story). These are
  collected separately, with the narrator's own word in quotation marks: '"They"
  closed Reporter's account.'
"""

from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING

from ntnrt.nlp.accusing_words import is_accusing
from ntnrt.nlp.factuality import assess_factuality, is_quoted, taken_back
from ntnrt.nlp.phrases import (
    core_tokens,
    direct_object,
    is_called_person,
    is_job_title_misparse,
    noun_phrase,
)
from ntnrt.nlp.referents import PERSON_NOUNS, PLURAL_POLICE, ReferentTracker, role_word
from ntnrt.nlp.spacy_loader import get_nlp, spell_out_badges, text_of
from ntnrt.nlp.voice import passive_agent, passive_auxiliaries, subject

if TYPE_CHECKING:
    from collections.abc import Callable

    from spacy.tokens import Doc, Token

# Verbs that already pass judgment. See rulesets/_categories/accusations.yaml.
ACCUSATION_VERBS = {
    "abduct", "abuse", "assault", "attack", "blackmail", "bribe", "defraud", "extort",
    "fabricate", "falsify", "frame", "harass", "kidnap", "lie", "molest", "murder",
    "plant", "rape", "rob", "steal", "violate", "assassinate", "massacre", "stalk", "bully",
    "scam", "scamme", "swindle", "con", "embezzle", "vandalize", "trespass", "slander", "defame",
    "discriminate", "retaliate", "conspire", "collude", "coerce", "perjure", "exploit",
    "intimidate", "cheat", "commit", "groom", "fraud", "fraude", "hack", "harm", "tamper", "forge", "withhold", "conceal", "suppress",
}

# "Covered up his badge" can be seen, "covered up the shooting" is an accusation.
_PHYSICAL_COVERED = {
    "face", "body", "camera", "lens", "badge", "tag", "wound", "cut", "bruise", "hole",
    "window", "furniture", "car", "mouth", "eye", "head", "hand",
}

_STATES = {
    "be", "have", "become", "seem", "appear", "remain", "stay", "live", "work", "belong", "own",
    "cost", "mean", "matter", "deserve", "need", "contain", "include", "exist", "last", "weigh",
    "happen", "occur", "suffer", "survive", "do", "manage", "keep", "bleed",
}
_THOUGHTS = {
    "think", "feel", "know", "believe", "want", "like", "love", "hate", "fear", "wish", "hope",
    "understand", "expect", "doubt", "enjoy", "decide", "realise", "realize", "remember",
    "forget", "recognise", "recognize", "wonder", "assume", "learn", "guess", "suppose",
    "imagine", "intend", "plan", "choose", "consider", "regret", "trust", "worry", "care",
    "see", "hear", "notice", "watch", "observe", "witness", "smell", "find", "look",
    "discover", "pretend", "act", "behave", "dream", "try", "attempt", "fail", "care", "prefer", "ignore", "research", "pursue", "elect",
}
_SPEECH = {
    "say", "tell", "ask", "explain", "state", "claim", "admit", "deny", "promise", "agree",
    "complain", "reply", "respond", "answer", "mention", "insist", "suggest", "warn", "advise",
    "inform", "order", "demand", "accuse", "swear", "argue", "discuss", "describe", "threaten",
    "blame", "thank", "greet", "repeat", "add", "request", "allege", "swear", "mock", "insult",
    "talk", "curse", "joke", "lecture", "convince", "persuade", "beg", "invite", "recommend", "instruct",
}
_NOT_OBSERVED = _STATES | _THOUGHTS | _SPEECH | {"let", "cause", "ruin", "destroy"}

# Without an object or a place these say nothing: "Reporter took."
_INCOMPLETE_ALONE = {
    "put", "take", "give", "bring", "make", "send", "throw", "grab", "hit", "push", "pull",
    "get", "go", "come", "hand", "move", "stop", "start", "begin", "continue", "finish", "call",
    "kick", "punch", "hold", "carry", "write", "report", "block", "borrow", "drive", "cut",
    "hurt", "refuse", "walk", "speak", "turn", "set", "show", "search", "treat", "charge",
    "twist", "pick", "drop", "open", "close", "touch", "hang", "wait", "meet", "end", "file",
    "log", "advance", "opt", "dispute", "attend", "incur", "owe", "check", "pay", "proceed",
    "use", "help", "reference", "direct", "slip", "recommend", "receive", "provide", "request", "submit",
}
_SAYS_NOTHING_ALONE = {"date", "identify", "report", "list", "note", "provide", "make", "mark", "base", "require", "bring", "place"}
_NEEDS_MORE = {"send", "refer", "place", "give", "put", "hand", "refuse", "provide", "sell", "show", "offer"}
# "Reporter got a letter on", "The cleaners slipped on a few": something is missing
_DANGLING = {"as", "of", "at", "for", "on", "with", "than", "to", "from", "and", "or", "the", "a",
             "other", "having", "dated", "few", "only", "being"}
_APPROXIMATE = {"almost", "nearly", "about", "approximately", "around", "roughly", "over", "under"}
# These take the action they introduce with them: "started recording"
_WITH_ACTION = {"start", "begin", "continue", "stop", "refuse", "proceed", "finish", "help"}

# "I ordered him to leave": the order is an act; what he then did is not told
_ORDERS = {"order", "command", "direct", "instruct", "tell", "ask"}
# Where someone "responded to": a call that was answered in person, not in words
_SCENES = {
    "scene", "location", "address", "area", "intersection", "block", "street", "corner", "house",
    "home", "apartment", "residence", "building", "lobby", "floor", "cell", "station", "hospital",
    "school", "store", "park", "lot", "hallway", "yard", "emergency", "accident", "crash",
    "collision", "headquarters", "avenue", "road", "precinct", "alarm", "fight", "disturbance", "fire", "shooting", "robbery", "burglary",
}

_MADE_SOMEONE_ACT = {"force", "get", "allow", "require", "enable", "encourage", "push", "press"}

_THINGS = {
    "car", "van", "truck", "vehicle", "bus", "train", "tram", "taxi", "cruiser", "motorcycle",
    "bike", "bicycle", "scooter", "ambulance", "helicopter", "drone", "dog", "cat", "horse",
    "door", "window", "gate", "glass", "bottle", "phone", "camera", "ticket", "letter",
    "package", "parcel", "light", "alarm", "siren", "ladder", "shelf", "chair", "table",
    "aircraft", "airplane", "plane", "jet",
    "branch", "tree", "bag", "box", "knife", "gun", "taser", "bullet", "stone", "rock", "ball",
}
# They act through people: "The bank closed my account"
_ORGANISATIONS = {
    "company", "bank", "agency", "bureau", "lender", "servicer", "merchant", "seller", "store", "shop",
    "court", "department", "firm", "insurer", "union", "office", "hospital", "clinic", "school",
    "university", "college", "dealership", "dealer", "creditor", "collector", "processor", "underwriter",
    "landlord", "contractor", "team", "staff", "airline", "employer", "provider", "business", "crew", "institution",
    "squad", "services", "service", "maintenance",
}
# They do nothing themselves, but what was done to them is on record: "My loan was sold"
_RECORDS = {
    "account", "loan", "mortgage", "payment", "check", "cheque", "card", "claim", "charge", "fee",
    "money", "fund", "refund", "application", "request", "complaint", "dispute", "form",
    "document", "documentation", "paperwork", "file", "order", "item", "product", "house", "home",
    "apartment", "property", "deposit", "bankruptcy", "debt", "bill", "policy", "transaction",
    "transfer", "purchase", "contract", "appointment", "deferment", "forbearance", "lien", "autopay",
    "engine", "part", "bolt", "panel", "lock", "key", "computer", "laptop", "wallet", "purse",
    "trade", "amount", "inquiry", "statement", "notice", "case", "response", "score",
}
# What is done to a thing and leaves a trace: "The security inspection was completed"
_RECORDED = {
    "submit", "complete", "replace", "remove", "send", "return", "deliver", "close", "sign", "move", "install",
    "cancel", "mail", "refund", "transfer", "repair", "tow", "lock", "disconnect", "shut", "open", "attach",
    "delete", "add", "check", "approve", "deny", "reject", "pull", "press", "don", "disarm", "bring", "change",
    "prepare", "pass", "finalize", "finalise", "start", "park", "deactivate", "activate", "tape", "unlock", "load",
}
_SOME_OF = {"all", "some", "most", "both", "half", "several", "many", "part"}
# What a thing does that can be seen or heard: "The fuel pump came out"
_SEEN_OF_THINGS = {
    "smoke", "burn", "fall", "break", "crack", "leak", "explode", "ring", "crash", "spill", "roll", "slide",
    "collapse", "arrive", "exit", "stop", "extinguish", "activate", "melt", "ignite", "shatter", "smolder", "smoulder", "chime",
}
_NOT_A_THING = {"chance", "score", "balance", "price", "rate", "debt", "payment", "value", "income", "truth", "news", "heart", "landing"}
# Without a subject: "Received a statement". Often the narrator, but not always.
_NO_PERSON = "(No person named)"

# Sayings and verdicts, not acts: "they dropped the ball"
_VERDICTS = {("drop", "ball"), ("save", "day"), ("make", "error"), ("make", "mistake")}
# "I was contacted and billed": what was done to me, although no "was" is repeated
_DONE_TO_SOMEONE = {"bill", "charge", "arrest", "handcuff", "fire", "evict", "detain", "search", "beat"}
_CALENDAR = {
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february", "march",
    "april", "may", "june", "july", "august", "september", "october", "november", "december", "today", "yesterday",
}
# "The letter I received": what the relative clause was done to
_HANDLED = _THINGS | _RECORDS | {"email", "e-mail", "message", "voicemail", "call", "text", "copy", "photo", "video", "receipt", "offer"}
_JUDGMENTS = {
    "drunk", "drunken", "crazy", "psychotic", "brutal", "violent", "aggressive", "angry",
    "furious", "rude", "corrupt", "evil", "vicious", "cruel", "nasty", "horrible", "stupid",
    "racist", "dangerous", "mean", "awful", "terrible", "disgusting", "filthy", "arrogant",
}
_PLACE_ADVERBS = {
    "ahead", "around", "aside", "away", "back", "backwards", "closer", "down", "downstairs",
    "forward", "home", "in", "indoors", "inside", "off", "on", "out", "outdoors", "outside",
    "over", "past", "through", "up", "upstairs", "together", "apart", "online",
}
_NOT_A_PLACE = {
    "as", "because", "despite", "like", "without", "during", "until", "till", "since",
    "for", "due", "except", "besides", "regarding", "per", "whilst",
}
_MONTHS = {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"}
_WHERE_OR_WITH_WHAT = {
    "in", "on", "at", "near", "from", "to", "into", "onto", "inside", "outside", "behind", "across", "through", "toward",
    "towards", "with", "via", "under",
}
_JUDGED_MANNER = {"force", "reason", "purpose", "anger", "rage", "violence", "cruelty", "malice",
                  "hatred", "justification", "consent", "aggression", "contempt", "pain", "panic"}
_JUDGED_RESULTS = {"advantage", "havoc", "chaos", "damage", "harm", "distress", "stress", "hardship",
                   "practice", "tactic", "language"}
_FIRST_PERSON = {"i": "Reporter", "me": "Reporter", "my": "Reporter's", "mine": "Reporter's"}
_POSSESSIVES = {"his", "her", "their", "its", "our"}
_UNCLEAR = {"he", "she", "they", "we", "him", "her", "them", "us", "it"}
_PERCEIVED_BY = {"see", "watch", "notice", "observe", "witness", "film", "record", "hear"}


# "On June 1st, 2025 a passenger ...": without a comma after the year, the parser
# takes "2025" for the subject.
_YEAR_WITHOUT_COMMA = re.compile(r"(\d(?:st|nd|rd|th)?, (?:19|20)\d\d)(?= [A-Za-z])")


# "Fell face first", "he rear ended a van": without a hyphen the parser takes "face"
# for a verb and "he" for somebody who reared
_READ_AS_VERB = re.compile(r"\b(face|head|rear)[ ](first|ended|ending)\b")


# "my roommate Kevin Marsh" is Kevin Marsh
_RELATION_BEFORE_NAME = re.compile(r"^(?:[Mm]y|[Hh]is|[Hh]er|[Tt]heir|[Oo]ur) (?:[a-z-]+ )+(?=[A-Z])")


class UnclearError(Exception):
    """The clause cannot be stated without a guess."""


def _hides_wrongdoing(verb: Token) -> bool:
    if verb.lemma_ != "cover" or not any(c.lower_ == "up" for c in verb.children):
        return False
    covered = [c for c in verb.children if c.dep_ in {"dobj", "nsubjpass"}]
    return any(c.lemma_ not in _PHYSICAL_COVERED and c.ent_type_ != "PERSON"
               and c.lower_ not in {"me", "him", "her", "us", "them"} for c in covered)


def as_parsed(text: str) -> str:
    """The words as the parser gets them. Whoever looks for a sentence in its document must look for these."""
    return _READ_AS_VERB.sub(r"\1-\2", _YEAR_WITHOUT_COMMA.sub(r"\1,", spell_out_badges(text)))


def prepare(text: str) -> tuple[Doc, Callable[[int], int]]:
    """The narrative as the parser reads it best, and where a position in it stands in ``text``."""
    commas = [m.end() for m in _YEAR_WITHOUT_COMMA.finditer(text)]
    return get_nlp()(as_parsed(text)), lambda position: position - sum(
        comma + number < position for number, comma in enumerate(commas)
    )


def observed_events(
    text: str, names: list[str], past_tense: Callable[[str], str], unclear: list[str] | None = None,
    told: list[Token] | None = None, hedges: dict[tuple[str, int], str] | None = None,
    sources: dict[str, str] | None = None, places: dict[str, list[int]] | None = None,
) -> list[str]:
    """
    Every event the narrator asserts, as "actor did something.", in the order told.

    Args:
        unclear: Receives the events in which a pronoun could mean several people
        told: Receives the verb of every event in either list
        hedges: Words to mark as the narrator's claim: see `ntnrt.render.neutral.hedged_words`
        sources: Receives, for every event in either list, the sentence that tells it, verbatim
        places: Receives, for every event in either list, where in ``text`` its verb stands, each time it is told
    """
    doc, position = prepare(text)
    # "XXXX" stands for anybody
    referents = ReferentTracker([n for n in names if not re.search(r"X{2,}", n)])
    referents.hedges = _find_hedged(doc, hedges or {})
    events: list[str] = []
    previous = None
    sentences = list(doc.sents)
    for sent, following in zip(sentences, [*sentences[1:], None], strict=True):
        if previous is not None:
            referents.finish_sentence(previous)
        previous = sent
        verbatim = " ".join(text[position(sent.start_char):position(sent.end_char)].split())
        for token in sent:
            if token.pos_ != "VERB" or not is_told_event(token):
                continue
            who = subject(token)
            if following is not None and who is not None and taken_back(noun_phrase(who), following.text):
                continue
            try:
                events.append(_state(token, referents, past_tense))
                if sources is not None:
                    sources.setdefault(events[-1], verbatim)
                if places is not None:
                    places.setdefault(events[-1], []).append(position(token.idx))
                if told is not None:
                    told.append(token)
            except UnclearError:
                if unclear is None:
                    continue
                referents.verbatim = True
                try:
                    sentence = _state(token, referents, past_tense)
                    unclear.append(sentence)
                    if sources is not None:
                        sources.setdefault(sentence, verbatim)
                    if places is not None:
                        places.setdefault(sentence, []).append(position(token.idx))
                    if told is not None and ('"' in sentence or sentence.startswith(_NO_PERSON)):
                        told.append(token)
                except UnclearError:
                    pass
                finally:
                    referents.verbatim = False
    if unclear is not None:
        unclear[:] = dict.fromkeys(e for e in unclear if ('"' in e or e.startswith(_NO_PERSON)) and e not in events)
    return list(dict.fromkeys(events))


def _find_hedged(doc: Doc, hedges: dict[tuple[str, int], str]) -> dict[int, str]:
    """The same hedges by token."""
    used: Counter[str] = Counter()
    found = {}
    for match in re.finditer(r"[\w'’-]+", text_of(doc)) if hedges else ():
        word = match[0].lower()
        hedge = hedges.get((word, used[word]))
        span = doc.char_span(*match.span(), alignment_mode="expand") if hedge else None
        if hedge and span is not None:
            found[span.start] = hedge
        used[word] += 1
    return found


def is_told(excerpt: str, told: list[Token]) -> bool:
    """
    True if everything the excerpt says took place is among the listed events.

    "To call the branch" is, when "tried to call the branch" was listed.
    """
    excerpt = as_parsed(excerpt).strip(" .,;")
    if not told or not excerpt:
        return False
    doc = told[0].doc
    listed = {t.i for t in told}
    found = [m.start() for m in re.finditer(re.escape(excerpt), text_of(doc))]
    for start in found:
        span = doc.char_span(start, start + len(excerpt), alignment_mode="expand")
        if span is None:
            continue
        past = [t for t in span if t.pos_ == "VERB" and _is_past(t)]
        if past:
            if any(t.i not in listed for t in past):
                return False
        elif not any(t.dep_ == "xcomp" and t.head.i in listed for t in span):
            return False
    return bool(found)


def verbs_not_told(start: int, end: int, told: list[Token]) -> list[str]:
    """
    The past verbs between two positions of the narrative that are not among the listed events.

    "I messaged him and he called me names": "called", when only the message was listed. What somebody
    was, thought or is described by ("a man named Cole") is no act that could be missing.
    """
    listed = {token.i for token in told}
    span = told[0].doc.char_span(start, end, alignment_mode="expand") if told else None
    return [
        t.lower_ for t in span or []
        if t.pos_ == "VERB" and _is_past(t) and t.i not in listed
        and t.lemma_.lower() not in _STATES | _THOUGHTS and t.dep_ not in {"amod", "acl"}
    ]


# -- which clauses count -----------------------------------------------------

def _is_accusing_verb(verb: Token) -> bool:
    return is_accusing(verb.lower_, "verb") or is_accusing(verb.lower_, "check-verb")


def _lacks_subject(verb: Token) -> bool:
    """"Received a statement", "On Monday received a bill": nobody is named."""
    if subject(verb) is not None or passive_auxiliaries(verb):
        return False
    first = verb
    while first.dep_ == "conj":
        first = first.head
    if first.dep_ != "ROOT" or first.pos_ != "VERB" or first.tag_ not in {"VBD", "VBN"}:
        return False
    if any(c.dep_ not in {"prep", "advmod", "npadvmod", "punct"} and not c.is_space for c in first.lefts):
        return False
    before = first.nbor(-1) if first.i > first.sent.start else None
    is_date = before is not None and (before.lower_ in _CALENDAR or before.ent_type_ == "DATE" or "/" in before.text)
    if before is not None and before.pos_ in {"NOUN", "PROPN"} and not is_date:
        return False  # "On 1/2/2017 commerce bank sent me a letter": the bank is named
    went = verb.lemma_ in {"go", "return", "drive", "walk"} and any(c.dep_ == "prep" and _is_place(c, alone=False) for c in verb.rights)
    return verb.tag_ in {"VBD", "VBN"} and (went or direct_object(verb) is not None)


def _object_is_complete(verb: Token, clause: Token) -> bool:
    """
    "I received a letter that they have closed it": the letter is what I received.

    "They took my car it was awful" runs on without a comma: the car is what they took.
    """
    if clause.dep_ != "ccomp":
        return False
    if verb.lemma_ in {"go", "come", "return", "drive", "walk"}:
        return any(c.dep_ == "prep" and _is_place(c, alone=False) and c.i < clause.i for c in verb.rights)
    thing = direct_object(verb)
    if thing is None or thing.pos_ != "NOUN" or thing.i > clause.i or verb.lemma_ in {"notify", "alert", "remind", "make"}:
        return False
    marked = any(c.dep_ == "mark" and c.lower_ == "that" for c in clause.children)
    return marked or any(c.dep_ in {"nsubj", "nsubjpass"} and c.i > thing.i for c in clause.children)


def is_told_event(verb: Token) -> bool:
    lemma = verb.lemma_.lower()
    thing = direct_object(verb)
    if thing is not None and (lemma, thing.lemma_.lower()) in _VERDICTS and not _is_reporter(verb):
        return False
    if thing is not None and thing.i > verb.i and verb.nbor().text == ",":
        return False  # "After the aircraft rotated, the team and I saw it"
    if (verb.dep_ == "conj" and thing is None and lemma in _DONE_TO_SOMEONE and not _auxiliaries(verb)
            and passive_auxiliaries(verb.head)):
        return False
    # "seen by a doctor", "admitted to hospital"
    treated = lemma in {"see", "admit"} and passive_auxiliaries(verb)
    seen = treated or _is_own_attempt(verb) or _went_to_scene(verb) or _let_go(verb) or _ordered(verb) is not None or _ordered_a_thing(verb)
    if lemma in _NOT_OBSERVED and not seen:
        return False
    # The narrator's own admissions stay: "I lied to the officer"
    if (lemma in ACCUSATION_VERBS or _is_accusing_verb(verb) or _hides_wrongdoing(verb)) and (passive_auxiliaries(verb) or not _is_reporter(verb)):
        return False
    if not _is_past(verb) or is_job_title_misparse(verb):
        return False
    if not _let_go(verb) and any(
        c.dep_ in {"ccomp", "acomp"} and not is_quoted(c) and not _object_is_complete(verb, c) for c in verb.rights
    ):
        return False  # "found that ...", "got angry"
    # "called 911 to report it" still says "called 911"; "forced me to sit" does not
    # say "forced me". "Went to help" is what for, not what happened, and "stopped to
    # talk" is not "stopped talking".
    aims = [c for c in verb.rights if c.dep_ == "xcomp"
            and any(a.tag_ == "TO" for a in c.children)]
    complete = direct_object(verb) is not None and lemma not in _MADE_SOMEONE_ACT
    if lemma in {"call", "move", "go", "come", "return", "walk", "drive", "run"}:
        # "I moved to the front to look", "I called to ask"
        complete = complete or lemma == "call" or any(
            c.dep_ == "prep" and _is_place(c, alone=False) and c.i < aims[0].i for c in verb.rights if aims)
    if lemma in {"start", "begin", "continue", "proceed"} and any(c.lemma_.lower() in _NOT_OBSERVED - _STATES - {"try", "attempt"} for c in aims):
        return False  # "proceeded to tell me"
    if aims and not complete and (lemma not in _WITH_ACTION or lemma == "stop") and not seen:
        return False
    if not _is_reporter(verb) and lemma in _WITH_ACTION - {"refuse"} and any(
        c.dep_ == "xcomp" and (c.lemma_.lower() in ACCUSATION_VERBS or _is_accusing_verb(c)) for c in verb.rights
    ):
        return False  # "started harassing me"
    if any(c.dep_ == "dobj" and c.lemma_.lower() in _JUDGED_RESULTS for c in verb.children):
        return False
    # "called me a liar"
    names = lemma in {"call", "name", "label", "declare", "deem", "make", "find", "keep", "leave", "render", "mark"}
    if any(c.dep_ == "oprd" and c.i > verb.i and (names or direct_object(verb) is None) and c.pos_ != "PROPN" and not is_called_person(c) for c in verb.children):
        return False
    return assess_factuality(verb).is_asserted


def _is_own_attempt(verb: Token) -> bool:
    """"I tried to log in". What others tried is a guess at their aim."""
    if verb.lemma_.lower() not in {"try", "attempt"} or not _is_reporter(verb):
        return False
    aim = next((c for c in verb.rights if c.dep_ == "xcomp"), None)
    return (
        aim is not None and aim.lemma_.lower() not in _NOT_OBSERVED
        and any(c.dep_ in {"dobj", "prep", "prt"} for c in aim.rights)
        and not any(c.dep_ in {"ccomp", "advcl"} for c in aim.children)
    )


def _went_to_scene(verb: Token) -> bool:
    """"Other officers responded to the scene": they went there."""
    who = subject(verb)
    if verb.lemma_.lower() != "respond" or who is not None and who.lower_ == "who":
        return False  # "He asked who was responding to the scene"
    return any(
        noun.dep_ == "pobj" and (noun.lemma_.lower() in _SCENES or noun.ent_type_ == "FAC")
        for prep in verb.rights if prep.lower_ == "to" for noun in prep.children
    )


def _let_go(verb: Token) -> bool:
    """"She let go of the rope"."""
    if verb.lemma_.lower() != "let" or verb.i + 2 >= verb.sent.end:
        return False
    return verb.nbor().lower_ == "go" and verb.nbor().head == verb and verb.nbor(2).lower_ == "of"


def _ordered(verb: Token) -> Token | None:
    """What somebody was ordered to do: "leave" in "I ordered him to leave"."""
    if verb.lemma_.lower() not in _ORDERS or passive_auxiliaries(verb):
        return None
    whom = direct_object(verb)
    if whom is None or whom.lower_ == "it" or not (whom.pos_ == "PRON" or _is_person(whom)):
        return None  # "I ordered a card to replace it"
    what = next((c for c in verb.rights if c.dep_ == "xcomp" and any(a.tag_ == "TO" for a in c.children)), None)
    if what is None or verb.lemma_.lower() not in {"tell", "ask"}:
        return what
    # In words that may be a judgment, or no order: "told me to 'back off'", "asked me to be honest"
    told = {t.lemma_.lower() for t in what.subtree}
    plain = not any(t.is_quote or is_quoted(t) for t in what.subtree) and "why" not in told
    return what if plain and what.lemma_.lower() not in _STATES - {"keep", "work", "stay"} | _THOUGHTS else None


def _ordered_a_thing(verb: Token) -> bool:
    """"I ordered a cake", "she ordered a CT scan": no words, but an act."""
    thing = direct_object(verb)
    return verb.lemma_.lower() == "order" and thing is not None and thing.pos_ in {"NOUN", "PROPN"} and not _is_person(thing)


def _is_reporter(verb: Token) -> bool:
    who = subject(verb)
    return who is not None and who.lower_ == "i"


def _auxiliaries(verb: Token) -> list[Token]:
    """Own auxiliaries, or those shared by "was standing and shouting"."""
    own = [c for c in verb.children if c.dep_ in {"aux", "auxpass"} and c.i < verb.i]
    if own or verb.dep_ != "conj" or verb.head.tag_ != verb.tag_:
        return own
    if any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
        return own
    return _auxiliaries(verb.head)


def _is_past(verb: Token) -> bool:
    """Told as something that took place, not as a habit, a plan or an aim."""
    helpers = {a.lower_ for a in _auxiliaries(verb)}
    if verb.tag_ == "VBD":
        return True
    if verb.tag_ == "VBN" and _lacks_subject(verb):
        return True
    if verb.tag_ == "VBN":
        # "The crew consulted with the tower" is read as a participle too
        alone = (not helpers and verb.dep_ == "ROOT" and verb.lower_.endswith("ed")
                 and any(not c.is_punct for c in verb.rights)
                 and any(c.dep_ == "nsubj" and c.i < verb.i for c in verb.children))
        return alone or bool(helpers & {"was", "were", "got", "had", "have", "has", "'ve", "’ve", "ve", "been"})
    if verb.tag_ == "VBG":
        return bool(helpers & {"was", "were"}) or {"have", "been"} <= helpers
    if verb.tag_ == "VB" and "did" in helpers:
        # "I did buy a car", not "Did I buy a car"
        who = subject(verb)
        did = next(a for a in _auxiliaries(verb) if a.lower_ == "did")
        return who is not None and who.i < did.i
    if verb.tag_ == "VB":
        # "I saw a man punch a cyclist", "... reach into his coat and pull out a knife"
        if verb.dep_ == "conj" and not helpers and not any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
            return verb.head.tag_ == "VB" and _is_past(verb.head)
        seen = verb.head
        return (verb.dep_ == "ccomp" and not helpers and seen.lemma_.lower() in _PERCEIVED_BY
                and _is_past(seen) and _is_reporter(seen))
    if verb.tag_ == "VBP" and not helpers:
        # "He take my bag": a present verb that does not fit its subject is a
        # learner's past tense. "He takes" and "I take" may be habits.
        who = subject(verb)
        return who is not None and (who.lower_ in {"he", "she"} or who.ent_type_ == "PERSON" and "XX" not in who.text)
    return False


# -- how they are stated -----------------------------------------------------

def _state(verb: Token, referents: ReferentTracker, past_tense: Callable[[str], str]) -> str:
    who = subject(verb)
    passive = passive_auxiliaries(verb)
    agent = passive_agent(verb)
    kept: set[int] = set()  # What the line holds already

    if who is None and referents.verbatim and _lacks_subject(verb):
        rest = _rest(verb, referents, skip=set(), kept=kept)
        if len(rest) < 2 or rest[-1].strip(".,") in _DANGLING:
            raise UnclearError
        return " ".join([_NO_PERSON, _past(verb, past_tense), *rest, *_details(verb, referents, kept, "")]).rstrip(".") + "."
    before = _object_before(verb)
    if who is None or _is_misread(verb) or (before is None and _object_is_elsewhere(verb)):
        raise UnclearError
    if agent is not None and (
        _is_person(agent) or agent.lemma_.lower() in _ORGANISATIONS or agent.lemma_.lower() in _THINGS and any(True for _ in agent.lefts)
    ):
        # "I was hit by Smith": Smith hit Reporter
        relative = who.lower_ in {"that", "which", "who"}
        actor, done_to = name_actor(agent, referents), (name_actor if relative else _person_or_thing)(who, referents)
        if who.pos_ != "PROPN" and done_to.split()[0] in {"A", "An", "The", "This", "One", "Some", "Another", "All", "Both"}:
            done_to = done_to[0].lower() + done_to[1:]
        words = [_past(verb, past_tense), done_to]
        rest = _rest(verb, referents, skip={verb.i}, kept=kept)
    else:
        if verb.dep_ == "conj" and who.lower_ in {"which", "that"}:
            raise UnclearError  # "I drove to a branch which was far away and completed the form"
        actor = name_actor(who, referents)
        # "I saw them leave": "They" left
        actor = {'"him"': '"he"', '"her"': '"she"', '"them"': '"they"', '"us"': '"we"'}.get(actor, actor)
        several = who.tag_ in {"NNS", "NNPS"} or actor in {'"they"', '"we"'}
        words = [_verb_phrase(verb, passive, past_tense, actor, several=several)]
        rest = _rest(verb, referents, skip=set(), kept=kept)
        if before is not None:
            if who.lower_ == "it" or _head_is_generic(before):
                raise UnclearError
            described = core_tokens(before)
            while described and described[0].pos_ == "ADV":
                described = described[1:]  # "Previously the case I opened"
            thing = _words(described, referents)
            if before.sent.start in {t.i for t in core_tokens(before)}:
                thing[0] = thing[0].lower() if thing[0] in {"The", "A", "An", "This", "That"} else thing[0]
            to_whom = any(c.dep_ == "dative" and c.pos_ == "PRON" for c in verb.children)
            first = 1 if to_whom or rest[:1] and rest[0] in _PLACE_ADVERBS and len(rest) == 1 else 0
            rest = [*rest[:first], *thing, *rest[first:]]
        alone = _SAYS_NOTHING_ALONE if passive else _INCOMPLETE_ALONE - {"call", "write"}
        if who.pos_ in {"NOUN", "PROPN"} and _is_person(who):
            alone = alone - {"come"}  # "More officers came"
        if not rest and verb.lemma_.lower() in alone:
            raise UnclearError
    if who.lower_ in {"bitch", "bastard", "asshole", "motherfucker"} and not any(True for _ in who.lefts):
        raise UnclearError  # An insult shouted at somebody, not who did it
    if any(noun is not None and _is_run_together(noun) for noun in (who, direct_object(verb))):
        raise UnclearError
    if verb.lemma_ == "call" and direct_object(verb) is None and any(c.lower_ == "for" for c in verb.rights):
        raise UnclearError  # "I called for the checklist" is not a phone call
    given = [c for c in verb.rights if c.dep_ in {"dobj", "dative"}]
    if verb.lemma_.lower() in _NEEDS_MORE and len(given) == 1 and given[0].lemma_.lower() in PERSON_NOUNS and not passive and len(rest) <= 3:
        raise UnclearError  # "the information I sent the guy"
    if verb.lemma_.lower() in _NEEDS_MORE and len(rest) == 1 and rest[0].strip('"') in {"Reporter", "him", "her", "them", "us"}:
        raise UnclearError  # "They sent me": sent what?
    if verb.lemma_.lower() == "rip" and "off" in rest:
        raise UnclearError  # "I was ripped off" is a judgment
    if any(w in {"it", "itself"} for w in rest):
        raise UnclearError
    if len(rest) > 1 and rest[-1].strip(".,") in _DANGLING:
        raise UnclearError
    if who.i and who.nbor(-1).text == "-" and not who.nbor(-1).whitespace_ and "-" not in actor:
        raise UnclearError  # "Our web-site was down" is not "Site was down"
    if verb.i and verb.nbor(-1).text == "-":
        raise UnclearError  # "re-opened" is not "opened"
    if any(t.lower_ == "i" and t.i and t.nbor(-1).text == "&" for t in verb.subtree):
        raise UnclearError  # The bank "M & I"
    if actor.split()[0].lower() in {"when", "while", "after", "as", "if"}:
        raise UnclearError  # "When the switch was pressed fire indication extinguished"
    if " but " in actor or "own" in rest and "the" in rest and rest[rest.index("own") - 1] == "the":
        raise UnclearError  # "A coworker overheard, but Cook told Grizzly to mind his own business"
    if actor.lstrip("Tthe ").startswith("."):
        raise UnclearError  # "... .an attorney"
    sentence = " ".join([actor, *words, *rest])
    if actor != "Reporter" and "XX" not in actor and re.search(rf"\b{re.escape(actor.lower())}\b", " ".join([*words[1:], *rest]).lower()):
        raise UnclearError  # "The passenger spoke to the passenger": one of them is somebody else
    if {'"they"', '"them"'} <= set(sentence.split()):
        raise UnclearError  # Two unknown groups
    if details := _details(verb, referents, kept, actor):
        sentence = " ".join([sentence.rstrip(","), *details])
    start = 2 if sentence[0] == '"' else 1
    return sentence[:start].upper() + sentence[start:].rstrip(".") + "."


def _verb_phrase(
    verb: Token, passive: list[Token], past_tense: Callable[[str], str], actor: str, *, several: bool
) -> str:
    if passive:
        plural = several or " and " in actor or any(a.lower_ == "were" for a in passive)
        was = "were" if plural and actor != "Reporter" else "was"
        being = "being " if any(a.lower_ == "being" for a in passive) else ""
        return f"{was} {being}{verb.lower_}"
    if verb.tag_ == "VBG":
        # "I was leaving" is not "I left"
        helper = next((a.lower_ for a in _auxiliaries(verb) if a.lower_ in {"was", "were"}),
                      "had been")
        if helper == "were" and actor == "Reporter":
            helper = "was"  # "My partner and I were ..."
        return f"{helper} {verb.lower_}"
    return _past(verb, past_tense)


def _past(verb: Token, past_tense: Callable[[str], str]) -> str:
    if verb.tag_ == "VBD" and not passive_auxiliaries(verb) or verb.tag_ == "VBN" and verb.lower_.endswith("ed"):
        return verb.lower_  # "submitted", as written
    return past_tense(verb.lemma_.lower())


def _is_misread(verb: Token) -> bool:
    """
    A verb whose subject the parser gave to the clause before it, or the reverse.

    In "I read the manual and the pilot called the tower" it can read "the manual and
    the pilot" as what I read, and "called" as what I did. The word before a verb
    without a subject of its own is then a noun, with no "and" between them.
    """
    def is_robbed(token: Token) -> bool:
        helpers = [c for c in token.children if c.dep_ in {"aux", "auxpass"} and c.i < token.i]
        if token.tag_ != "VBD" and not helpers or token.dep_ in {"relcl", "acl"}:
            return False
        if any(c.dep_ in {"nsubj", "nsubjpass", "cc"} and c.i < token.i for c in token.children):
            return False
        start = min([token, *helpers], key=lambda t: t.i)
        if start.i == token.sent.start:
            return False
        before = start.nbor(-1)
        while before.pos_ == "ADV" and before.i > token.sent.start:
            before = before.nbor(-1)
        # "The" before it: "due to this illegally reported information"
        return (before.pos_ in {"NOUN", "PROPN"} or before.tag_ == "DT") and before.i != verb.i

    if is_robbed(verb):
        return True
    if verb.lemma_ == "proceed" and passive_auxiliaries(verb):
        return True  # "I saw she was gone and proceeded to run"
    if verb.tag_ == "VBD" and passive_agent(verb) is not None and not passive_auxiliaries(verb):
        return True  # "a long-term and valued one, by the bank"
    if _changes_time(verb) or _lost_its_subject(verb):
        return True
    return any(
        is_robbed(token) and verb.i < token.i and token.nbor(-1) in verb.subtree
        and subject(token) is not None and subject(token) == subject(verb)
        for token in verb.sent
    )


def _lost_its_subject(verb: Token) -> bool:
    """
    "While I was flying it lost power and was damaged": the aircraft was, not I.

    The clause before "and" opened with "while" and another subject came in between.
    """
    if verb.dep_ != "conj" or any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
        return False
    clause = verb.head
    if not any(c.lower_ in {"when", "while", "after", "as", "before", "once"} and c.i < clause.i for c in clause.children):
        return False
    return any(t.dep_ in {"nsubj", "nsubjpass"} and t.pos_ == "PRON" and t.head.dep_ == "relcl"
               and t.tag_ == "PRP" for t in verb.doc[clause.i + 1:verb.i])


def _changes_time(verb: Token) -> bool:
    """
    "I wrote because they have no phone line and was given a number": who was given it?

    A verb without a subject that is past, joined to one that is not, in a side clause.
    """
    if verb.dep_ != "conj" or any(c.dep_ in {"nsubj", "nsubjpass"} for c in verb.children):
        return False
    if verb.tag_ == "VB":
        return False  # "I saw him stop and turn around": both were seen
    clause = verb.head
    while clause.dep_ == "conj":
        clause = clause.head
    helpers = {c.lower_ for c in clause.children if c.dep_ in {"aux", "auxpass"}}
    is_past = clause.tag_ == "VBD" or bool(helpers & {"was", "were", "did", "had", "have", "has"})
    return clause.dep_ in {"advcl", "relcl", "ccomp"} and not is_past and clause.tag_ != "VBG"


def _object_before(verb: Token) -> Token | None:
    """The letter in "the letter I received" and "the letter that they sent me"."""
    if verb.dep_ != "relcl" or passive_auxiliaries(verb) or not _object_is_elsewhere(verb):
        return None
    noun = verb.head
    moved = [c for c in verb.children if c.dep_ == "dobj"]
    if _starts_a_clause(verb):
        return None
    stranded = any(c.dep_ == "prep" and not any(True for _ in c.children) for c in verb.children)
    if stranded or any(c.i > verb.i for c in moved) or any(c.dep_ in {"xcomp", "ccomp"} for c in verb.children):
        return None  # "the bank I dealt with", "the payment they told me to make"
    return noun if noun.pos_ == "NOUN" and noun.lemma_.lower() in _HANDLED else None


def _starts_a_clause(verb: Token) -> bool:
    """
    "When I opened the door he pushed past me", read like "the door he pushed".

    A side clause has ended, no "that" follows it, and the verb has its own complement.
    """
    if verb.dep_ != "relcl" or any(c.lower_ in {"that", "which", "who"} for c in verb.children):
        return False
    before = verb.head
    while before.pos_ not in {"VERB", "AUX"} and before.head.i != before.i:
        before = before.head
    timed = any(c.lower_ in {"when", "while", "after", "as", "before", "once"} and c.i < before.i for c in before.children)
    return timed and any(c.dep_ in {"prep", "prt"} for c in verb.rights)


def _head_is_generic(noun: Token) -> bool:
    return any(c.lower_ in {"any", "no", "every", "each", "all", "last", "first", "only", "other"} for c in noun.children)


def _object_is_elsewhere(verb: Token) -> bool:
    """
    "A loan I had taken out", "which I deposited": what it was done to comes before.

    "The day I left" and "the place where we met" lack nothing.
    """
    if any(c.dep_ == "dobj" and c.i < verb.i for c in verb.children):
        return True
    clause = verb
    while clause.dep_ == "conj":
        clause = clause.head
    if _starts_a_clause(clause):
        return False
    if clause.dep_ != "relcl" or direct_object(verb) is not None or passive_auxiliaries(verb):
        return False
    who = subject(verb)
    has_when = any(c.lower_ in {"when", "where", "why"} for c in clause.children) or any(
        c.dep_ == "prep" and any(w.tag_ == "WDT" for w in c.children) for c in clause.children
    )  # "the address at which I lived"
    return not has_when and who is not None and who.lower_ not in {"who", "that", "which"} and (
        clause.head.lemma_.lower() not in {"time", "day", "night", "morning", "year", "month", "week", "way", "reason", "moment"}
    )


def _is_run_together(noun: Token) -> bool:
    """"As I held the bandage Officer Lane wrapped it": "the bandage Officer Lane" is nobody."""
    if noun.pos_ != "PROPN" or noun.i + 1 >= len(noun.doc) or noun.nbor().tag_ not in {"VBD", "VBN"}:
        return False
    return any(c.dep_ == "compound" and c.tag_ == "NN" and c.lower_ == c.text
               and c.lower_ not in PERSON_NOUNS for c in noun.subtree)


def _is_person(noun: Token) -> bool:
    return (noun.pos_ == "PROPN" or noun.lower_ in {"i", "me", "he", "him", "she", "her"}
            or noun.lemma_.lower() in PERSON_NOUNS)


def name_actor(noun: Token, referents: ReferentTracker) -> str:
    """Who a subject is: a name, "Reporter", or "a customer". Raises UnclearError if the text does not say."""
    if noun.lower_ in {"who", "that", "which"}:
        # "Dr. Stone, who photographed the bruise"
        clause = noun.head
        while clause.dep_ == "conj":
            clause = clause.head
        if clause.dep_ != "relcl":
            raise UnclearError
        if noun.lower_ == "which" and clause.head.dep_ == "pobj":
            raise UnclearError  # "a copy of the letter which arrived": the copy or the letter?
        return name_actor(clause.head, referents)
    if noun.lower_ == "i":
        return "Reporter"
    if noun.lower_ in {"someone", "somebody"}:
        return noun.lower_
    if noun.lower_ == "one":
        if (name := noun_phrase(noun))[:1].isupper() and " of " not in name:
            return name  # "One of the boys, Ethan Cole,"
        group = next((g for p in noun.children if p.lower_ == "of" for g in p.children), None)
        if group is not None and group.lower_ == "them" and referents.resolve_plural(group):
            return "one of the officers"
        if group is not None and group.lemma_.lower() in PERSON_NOUNS:
            return "one of the " + group.lower_
        raise UnclearError
    if noun.tag_ == "CD":
        if noun.dep_ == "nsubjpass" and any(c.text == "$" for c in noun.children):
            return "$" + noun.text  # "$12,000 was taken"
        raise UnclearError
    if referents.is_bare_name(noun):
        return _one_label(noun.text, referents)
    act = noun.head
    done_to = noun.dep_ == "nsubjpass" and (noun.lemma_.lower() in _RECORDS or act.lemma_.lower() in _RECORDED)
    if noun.dep_ == "nsubj":
        # "The pump came out", "The window cracked"
        moved = act.lemma_.lower() in {"come", "go"} and any(
            c.lower_ in {"out", "off", "loose", "apart"} for c in act.rights)
        done_to = (moved or act.lemma_.lower() in _SEEN_OF_THINGS) and noun.lemma_.lower() not in _NOT_A_THING
    if noun.pos_ == "NOUN" and not done_to and noun.lemma_.lower() not in PERSON_NOUNS | _THINGS | _ORGANISATIONS:
        raise UnclearError  # "The incident left me shaken" is not something seen
    return _person_or_thing(noun, referents)


def _without_description(noun: Token) -> list[Token]:
    """ "His partner, a tall blond woman" acts as "the partner"."""
    kept = core_tokens(noun)
    if noun.pos_ != "NOUN" or noun.lemma_.lower() not in PERSON_NOUNS:
        return kept
    aside = {t.i for c in noun.rights if c.dep_ == "appos" and not any(t.pos_ == "PROPN" for t in c.subtree) for t in c.subtree}
    kept = [t for t in kept if t.i not in aside]
    while aside and kept and kept[-1].is_punct:
        kept.pop()
    return kept


def _one_label(name: str, referents: ReferentTracker) -> str:
    """ "Marsh" and "Mr. Marsh" are "Officer Daniel Marsh" everywhere."""
    known = referents.full_name(name)
    return known if known and known not in name else name


def _person_or_thing(noun: Token, referents: ReferentTracker) -> str:
    if noun.pos_ == "PRON":
        return _pronoun(noun, referents)
    if noun.pos_ == "PROPN" or noun_phrase(noun)[:1].isupper() and noun.pos_ == "NOUN":
        name = _RELATION_BEFORE_NAME.sub("", noun_phrase(noun).split(" (")[0])
        shared = bool(set(name.split()) & {"my", "his", "her", "their", "our"})  # "Dr. Lee and her nurse"
        if not shared and name.split()[0].lower() not in {"i", "the", "a", "an", "my", "his", "her", "another", "our"}:
            return _one_label(name, referents)
    if noun.pos_ == "NOUN" and len(core_tokens(noun)) == 2:
        person = referents.person_at(noun)
        if person and person[0].isupper() and not person.startswith("Reporter's "):
            return person  # "My manager" is Tom Reese
    if not (words := _words(_without_description(noun), referents)):
        raise UnclearError  # Everything was a judgment or a mark
    return " ".join(words)


def _pronoun(token: Token, referents: ReferentTracker) -> str:
    word = token.lower_
    if word in _FIRST_PERSON:
        return _FIRST_PERSON[word]
    if word in {"he", "him", "she", "her"}:
        person = referents.resolve_singular(token)
    elif word in {"they", "them"}:
        person = referents.resolve_plural(token)
        person = person and "the officers"
    else:
        person = None  # it, we, us, this, myself, everything
    if person is None:
        acts = token.dep_ in {"nsubj", "nsubjpass"}
        recorded = token.dep_ == "nsubjpass" and token.head.lemma_.lower() in _RECORDED  # "It" was removed
        owns = token.i + 1 < len(token.doc) and token.nbor(1).text in {"'s", "’s"}
        thing = (word == "it" or word in {"this", "that"} and token.tag_ == "DT") and (recorded or not acts) and not owns
        if referents.verbatim and (thing or word in _UNCLEAR - {"it"}):
            return f'"{word}"'
        raise UnclearError
    return person


def _is_share(token: Token) -> bool:
    """"All of my debt"."""
    return token.lower_ in _SOME_OF and any(c.lower_ == "of" for c in token.children)


def _is_joined(token: Token) -> bool:
    """Written without a space after a sign, as in "$250" and "03/12"."""
    if not token.i:
        return False
    previous = token.nbor(-1)
    return not previous.whitespace_ and (previous.text in {"$", "€", "£", "#", "/"} or previous.text.endswith("/"))


def _is_judgment(word: str) -> bool:
    return word in _JUDGMENTS or is_accusing(word, "quality") or is_accusing(word, "check-quality")


def _words(tokens: list[Token], referents: ReferentTracker) -> list[str]:
    """The tokens as written, with "me" and "him" replaced and judgments left out."""
    words: list[str] = []
    left_out = {t.i for t in tokens if t.pos_ == "ADJ" and _is_judgment(t.lower_)}
    left_out |= {t.i for t in tokens if t.dep_ == "compound" and is_accusing(t.lower_, "person")}
    # "a very cruel and deceitful man" -> "a man"
    left_out |= {t.i for t in tokens if t.dep_ == "advmod" and t.head.i in left_out}
    left_out |= {t.i for t in tokens if t.i - 1 in left_out and (t.dep_ == "cc" or t.text == ",")}
    left_out |= {t.i for t in tokens if t.dep_ == "cc" and t.i + 1 in left_out}
    if any(t.dep_ == "amod" and t.pos_ == "VERB" and _is_judgment(t.lower_) for t in tokens):
        raise UnclearError  # "harassing language"
    inside = {t.i for t in tokens}
    # 'a "SMOKE" warning message' is a warning message
    quoted = {t.i for t in tokens if is_quoted(t) or any(mark in t.text for mark in ('"', "“", "”", "''", "``"))}
    if any(t.i in quoted and not t.is_punct and t.head.i not in inside for t in tokens):
        raise UnclearError
    aside = 0
    for token in sorted(tokens, key=lambda t: t.i):
        if token.is_space:
            continue
        # "Person X (without permission) took it": an aside is not part of the event
        aside += (token.text == "(") - (token.text == ")")
        if aside > 0 or token.text == ")":
            continue
        if token.dep_ in {"nsubj", "nsubjpass"} and token.lower_ == "i":
            raise UnclearError  # Another clause: "on the runway I advanced power"
        if token.i in quoted:
            continue
        word = token.lower_
        if token.tag_ == "PRP$":
            if word == "my":
                words.append("Reporter's")
            elif word in _POSSESSIVES:
                words.append("the")  # Whose is not certain
            else:
                raise UnclearError
        elif token.lower_ == "i":
            words.append("Reporter")  # "my husband and I"
        elif token.lower_ in {"they", "he", "she", "we"}:
            raise UnclearError  # "they credit agency": a slip for "the"
        elif words and token.lower_ == "the" == words[-1].lower():
            continue
        elif _is_share(token):
            words.append(token.text)
        elif token.pos_ == "PRON" and token.tag_ in {"PRP", "DT", "WP", "WDT"}:
            words.append(_pronoun(token, referents))
        elif token.i in left_out:
            if words and words[-1].lower() == "an":
                words[-1] = "a"
        elif token.text in {"(", ")", "[", "]", "{", "}"}:
            continue
        elif token.text != "#" and token.is_punct or token.text in {"'s", "’s"}:
            if words:
                words[-1] += token.text
        elif words and (words[-1].endswith("-") or _is_joined(token)):  # "$250", "and/or"
            words[-1] += token.text
        else:
            hedge = referents.hedges.get(token.i)
            if hedge:
                if words and words[-1].lower() == "a":
                    words[-1] += "n"
                words.append(hedge)
            if words and words[-1].lower() == "a" and role_word(token) != token.text:
                words[-1] += "n"
            firm = token.i + 2 < len(token.doc) and token.nbor(1).text in {"'s", "’s"} and token.nbor(2).pos_ == "PROPN"
            if token.pos_ == "PROPN" and not firm and referents.person_at(token):  # "Mike's Pizza" is no person
                # "Mr. Hale" is Victor Hale. The words before it belong to the name
                name = [token.text]
                for before in reversed(token.doc[:token.i]):
                    if before.pos_ != "PROPN" or before.i not in inside or not words or words[-1] != before.text:
                        break
                    name.insert(0, words.pop())
                written = " ".join(name)
                together = any(t.lower_ in PLURAL_POLICE for t in tokens)  # "Officers Lopez and Hanson"
                words.append(written if together else _one_label(written, referents))
                continue
            words.append(role_word(token))
    if words and words[-1] in {"and", "or"}:
        words.pop()
    return words


def _phrase(token: Token) -> list[Token]:
    """The phrase with the name it gives: "a rep named Derek Hinton", which `core_tokens` cuts to "a rep"."""
    tokens = {t.i: t for t in core_tokens(token)}
    for noun in [*tokens.values()]:
        for said in noun.children:
            if said.dep_ != "acl" or said.lower_ not in {"named", "called"} or noun.pos_ != "NOUN" or is_quoted(noun):
                continue
            name = next((c for c in said.children if c.dep_ in {"oprd", "dobj", "attr"} and c.pos_ == "PROPN"), None)
            if name is not None and not is_quoted(name) and name.nbor(-1).text not in {'"', "“"}:
                full = [t for t in name.lefts if t.dep_ in {"compound", "flat", "nmod"}]
                tokens |= {t.i: t for t in [said, *full, name]}
                if name.i + 2 < len(name.doc) and name.nbor(1).text == "," and name.i + 2 in tokens:
                    tokens[name.i + 1] = name.nbor(1)  # "a clerk named Ann Lee, employee number 5"
    return sorted(tokens.values(), key=lambda t: t.i)


def _is_point_in_time(child: Token) -> bool:
    """"On March 3rd", "at 9 PM". Not "the next morning": a line of a list does not say after what."""
    words = {t.lower_ for t in child.subtree}
    noun = child if child.dep_ == "npadvmod" else next((c for c in child.children if c.dep_ == "pobj"), None)
    if noun is None or noun.ent_type_ not in {"DATE", "TIME"} or words & {
        "next", "later", "ago", "same", "last", "after", "before", "that", "this", "number", "reference",
    }:
        return False
    clock = bool(words & {"am", "pm", "a.m.", "p.m.", "noon", "midnight"}) or any(re.fullmatch(r"\d+:\d\d", w) for w in words)
    return clock or bool(words & _CALENDAR) or any(t.lower_[:3] in _MONTHS and t.ent_type_ == "DATE" for t in child.subtree)


def _detail_tokens(child: Token) -> list[Token]:
    """
    The words of a detail. Not who acts next: the parser reads "at 4 PM, the manager, Greg Latham, fired me" as one time.
    """
    aside = {
        t.i for c in child.subtree if c.dep_ == "appos" and not any(t.like_num or any(map(str.isdigit, t.text)) for t in c.subtree)
        for t in c.subtree
    }
    tokens = [t for t in _phrase(child) if t.i not in aside]
    while tokens and tokens[0].pos_ == "ADV" and tokens[0].lower_ not in _APPROXIMATE:
        tokens = tokens[1:]  # "Finally on April 16th"
    while tokens and (tokens[-1].is_punct or tokens[-1].is_space):
        tokens = tokens[:-1]
    return tokens


def _is_whole(child: Token, tokens: list[Token]) -> bool:
    """Nothing of it is left out. "For a violation I did not commit" is not "for a violation"."""
    held = {t.i for t in tokens}
    return all(t.i in held or t.is_punct or t.is_space for t in child.subtree)


def _is_detail(verb: Token, child: Token, tokens: list[Token]) -> bool:
    """When, where, with what, for what or without what: said of this verb, and without a judgment."""
    if child.dep_ == "npadvmod" or child.dep_ == "prep" and _is_point_in_time(child):
        return _is_point_in_time(child)
    noun = next((c for c in child.children if c.dep_ in {"pobj", "pcomp"}), None)
    if child.dep_ != "prep" or noun is None or noun.pos_ == "PRON" or noun.ent_type_ in {"DATE", "TIME"}:
        return False
    if any(
        t.lemma_.lower() in _JUDGED_MANNER | _JUDGED_RESULTS and not (t.lower_ == "pain" and any(True for _ in t.lefts))
        or _is_judgment(t.lower_) or is_accusing(t.lower_, "verb") or is_accusing(t.lower_, "check-verb")
        or is_accusing(t.lower_, "person") or t.lower_ in {"alleged", "allegedly", "properly", "supposed", "substandard", "no"} or is_quoted(t)
        for t in child.subtree if t.i in {x.i for x in tokens}
    ):
        return False
    if any(
        c.lower_ == "with" and any(t.lower_ in _POSSESSIVES for t in c.subtree) for c in verb.rights if c.i <= child.i
    ):
        return False  # "with his hand on his gun": a posture, and whose is not certain. Nor did he come "on his gun"
    if child.lower_ in {"for", "without"}:
        return _is_whole(child, tokens) and not any(t.text in {'"', "“", "”"} for t in child.subtree)
    return noun.dep_ == "pobj" and child.lower_ in _WHERE_OR_WITH_WHAT


def _details(verb: Token, referents: ReferentTracker, kept: set[int], actor: str) -> list[str]:
    """
    What the narrator adds to the act, as written: "on May 3rd, 2025", "without asking", "with chest pain".

    Only what hangs on this very verb. A detail that cannot be stated whole and without a guess is left out;
    the event is true without it.
    """
    words: list[str] = []
    for child in [*verb.rights, *verb.lefts]:
        tokens = _detail_tokens(child)
        if child.i in kept or not tokens or not _is_detail(verb, child, tokens):
            continue
        after = tokens[-1].i + 1
        if after < verb.sent.end and verb.doc[after].tag_ in {"VBD", "VBZ", "VBP", "MD"}:
            continue  # "for $350 and the buyer sent": the buyer belongs to what follows
        try:
            detail = _words(tokens, referents)
        except UnclearError:
            continue
        said = " ".join(detail).rstrip(".,;:—- ")
        if len(detail) < 2 or '"' in said or said.split()[-1] in _DANGLING or set(detail) & {"it", "itself"}:
            continue
        if actor and re.search(rf"\b{re.escape(actor.lower())}\b", said.lower()) and actor != "Reporter":
            continue
        if child.i < verb.i and tokens[0].pos_ != "PROPN":
            said = said[0].lower() + said[1:]
        words.append(said)
    return words


def _rest(verb: Token, referents: ReferentTracker, skip: set[int], kept: set[int]) -> list[str]:
    """What completes the verb: object, particle, place. `kept` receives the parts taken. Nothing about when or how."""
    done_to = direct_object(verb)
    parts: list[list[str]] = []
    placed = False
    for child in verb.rights:
        word = child.lower_
        if child.i in skip or child.dep_ == "agent":
            continue
        if child.dep_ == "dative" and child.pos_ in {"PRON", "PROPN", "NOUN"}:
            parts.append([_person_or_thing(child, referents)])
        elif child == done_to or child.dep_ == "dobj":
            if child.pos_ == "PRON" and not _is_share(child):
                parts.append([_pronoun(child, referents)])
            else:
                parts.append([*_about(child), *_words(_phrase(child), referents)])
        elif child.dep_ == "prt":
            parts.append(_words([child], referents))
            for noun in (p for p in child.children if p.dep_ == "pobj"):
                parts.append(_words(core_tokens(noun), referents))  # "turned in both keys"
            place = next((p for p in child.children if p.dep_ == "prep"), None)
            if place is not None and not placed:
                parts.append(_words(_phrase(place), referents))
                placed = True
        elif child.dep_ == "advmod" and word in _PLACE_ADVERBS:
            parts.append(_words(core_tokens(child), referents))
        elif child.dep_ == "xcomp" and (verb.lemma_.lower() in _WITH_ACTION or _is_own_attempt(verb)):
            # "refused to help and left": he did leave
            left = {t.i for c in child.subtree if c.dep_ == "conj" and c.tag_ == "VBD" for t in c.subtree}
            parts.append(_words([t for t in core_tokens(child) if t.i not in left], referents))
        elif child == _ordered(verb):
            # "asked me to step out and got loud": getting loud was not asked
            left = {t.i for c in child.subtree if c.dep_ == "conj" and c.tag_ in {"VBD", "VBN"} for t in c.subtree}
            parts.append(_words([t for t in core_tokens(child) if t.i not in left], referents))
        elif child.dep_ in {"ccomp", "advcl", "xcomp"} and _let_go(verb) and child.lower_ == "go":
            parts.append(_words(core_tokens(child), referents))
        elif word == "with" and any(c.lower_ in _POSSESSIVES for p in child.children
                                    for c in p.children):
            placed = True  # "with their hands on their weapons": a posture, not a place
        elif child.dep_ in {"prep", "dative"} and not placed and _is_place(child, done_to is None):
            try:
                parts.append(_words(_phrase(child), referents))
                placed = True
                kept.add(child.i)
            except UnclearError:
                if done_to is None:
                    raise
    rest = [w for part in parts for w in part]
    # "rang the bell to let ...": what follows was not kept
    return rest[:-2] if rest[-2:] == ["to", "let"] else rest


def _about(noun: Token) -> list[str]:
    """The "almost" of "I paid almost $19": without it the amount is another one."""
    tokens = core_tokens(noun)
    if not any(t.like_num or t.tag_ == "CD" for t in tokens):
        return []
    at = min(t.i for t in tokens) - 1
    while at > 0 and noun.doc[at].text in {"{", "(", "["}:
        at -= 1
    before = noun.doc[max(at, 0)]
    return [before.lower_] if before.lower_ in _APPROXIMATE and before not in tokens else []


def _is_place(prep: Token, alone: bool) -> bool:
    """Where or with what; a time only if there is nothing else to complete the verb."""
    noun = next((c for c in prep.children if c.dep_ == "pobj"), None)
    if alone and prep.lower_ == "for" and noun is not None and noun.ent_type_ in {"DATE", "TIME"}:
        return True  # "was held for six hours"
    if prep.lower_ in _NOT_A_PLACE and not (prep.lower_ == "for" and prep.head.lemma_ == "wait"):
        return False
    if noun is None:  # "out of the van"
        inner = next((c for c in prep.children if c.dep_ == "prep"), None)
        return inner is not None and _is_place(inner, alone)
    if noun.lemma_.lower() in _JUDGED_MANNER:
        return False
    return alone or noun.ent_type_ not in {"DATE", "TIME"}
