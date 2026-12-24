"""
Conservative pronoun resolution for event actors and objects.

Naming the wrong person is worse than naming nobody, so a pronoun is resolved
only when the narrative leaves exactly one candidate (the "unique in discourse"
rule of CogNIAC, Baldwin 1997):

- "he"/"she": the only person mentioned so far who fits. Someone in the same
  sentence is enough if the text says that they are a he or a she. An unnamed
  person ("a passenger") is a candidate too, and is then called "the passenger".
- An object is never the subject of its own clause: in "Lopez told him to stop",
  "him" is not Lopez.
- "they": "Officers" only when police are the last group of people mentioned.

There is no preference for the subject or for the nearest person. In "I found my
father on the floor. Dawn Pratt was in the hallway. I lifted him into the bed."
the nearest person is the wrong one.

Names come from the entities extracted from the narrative, never from a list.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ntnrt.nlp.factuality import is_quoted
from ntnrt.nlp.phrases import noun_phrase
from ntnrt.nlp.voice import subject

if TYPE_CHECKING:
    from spacy.tokens import Doc, Span, Token

FEMALE_PRONOUNS = {"she", "her", "hers", "herself"}
_PERSONAL = {"he": "male", "him": "male", "she": "female", "her": "female"}

_FEMALE_TITLES = {"mrs", "ms", "miss", "madam"}
_MALE_TITLES = {"mr", "sir"}

# First names are weak evidence; they only rule a candidate out for the
# opposite pronoun. Job titles say nothing about gender.
MALE_FIRST_NAMES = {
    "marcus", "michael", "james", "john", "robert", "david", "william",
    "richard", "joseph", "thomas", "charles", "daniel", "paul", "peter", "mark",
    "steven", "kevin", "brian", "edward", "anthony", "luis", "carlos",
    "ahmed", "mohammed", "hassan", "derek", "greg", "victor", "oscar",
    "alan", "andrew", "antonio", "arjun", "benjamin", "brandon", "christopher", "colin",
    "dennis", "donald", "douglas", "eric", "ethan", "frank", "gary", "george", "gregory", "hans",
    "henry", "ibrahim", "ivan", "jack", "jacob", "jamal", "jason", "javier", "jeffrey", "jorge",
    "jose", "juan", "keith", "kenneth", "larry", "matthew", "miguel", "mohamed", "muhammad",
    "nathan", "neil", "nicholas", "omar", "patrick", "pedro", "philip", "rajesh", "raymond",
    "roger", "ronald", "ryan", "scott", "sergio", "simon", "stephen", "timothy", "tyler",
    "vladimir", "walter", "yusuf", "zachary",
}
FEMALE_FIRST_NAMES = {
    "patricia", "sarah", "amanda", "jennifer", "mary", "linda", "elizabeth",
    "barbara", "susan", "jessica", "karen", "nancy", "maria", "anna", "ana",
    "laura", "emily", "helen", "lisa", "sandra", "ellen", "lucy", "rosa",
    "fatima", "beth", "nina", "carla",
    "aisha", "alice", "amy", "angela", "anita", "anne", "brenda", "carmen", "carol",
    "caroline", "catherine", "charlotte", "christina", "cynthia", "deborah", "diana", "donna",
    "dorothy", "elena", "emma", "gabriela", "gloria", "greta", "hannah", "heather",
    "irene", "isabel", "janet", "joan", "judith", "julia", "julie", "katherine", "kathleen",
    "khadija", "laila", "lakshmi", "margaret", "martha", "melissa", "michelle", "mei", "monica",
    "natalie", "olga", "olivia", "paula", "priya", "rachel", "rebecca", "ruth", "samantha",
    "sharon", "sofia", "sophia", "stephanie", "svetlana", "teresa", "valentina", "victoria",
    "virginia", "yasmin", "zainab",
}

_MALE_NOUNS = {"man", "guy", "boy", "brother", "father", "dad", "son", "husband", "uncle",
               "nephew", "boyfriend", "grandfather", "landlord", "gentleman",
               "ex-husband", "ex-boyfriend", "stepfather"}
_FEMALE_NOUNS = {"woman", "girl", "sister", "mother", "mom", "mum", "daughter", "wife", "aunt",
                 "niece", "girlfriend", "grandmother", "landlady", "lady",
                 "ex-wife", "ex-girlfriend", "stepmother"}

_POLICE_NOUNS = {"officer", "cop", "police", "deputy", "sergeant", "detective", "trooper",
                 "constable", "policeman", "policewoman"}
PERSON_NOUNS = _POLICE_NOUNS | _MALE_NOUNS | _FEMALE_NOUNS | {
    "kid", "child", "person", "people", "baby", "toddler",
    "neighbor", "neighbour", "friend", "partner", "cousin", "roommate", "flatmate",
    "witness", "bystander", "stranger", "driver", "passenger", "manager", "boss",
    "employee", "coworker", "co-worker", "colleague", "doctor", "nurse", "paramedic", "lawyer",
    "attorney", "teacher", "student", "controller", "suspect", "supervisor", "guard", "teenager",
    "cyclist", "pedestrian", "clerk", "cashier", "waiter", "waitress", "customer", "tenant",
    "receptionist", "agent", "worker", "owner", "principal", "resident", "visitor", "patient",
    "firefighter", "medic", "conductor", "biker", "jogger", "runner", "protester", "client",
    "inspector", "technician", "trainer", "coach", "instructor", "cleaner", "cook", "chef",
    "electrician", "plumber", "builder", "mechanic", "judge", "reporter", "journalist",
    "caretaker", "janitor", "nanny", "babysitter", "carer", "intruder", "spectator", "bartender", "bouncer", "caller", "attendant", "surgeon",
    "pilot", "copilot", "captain", "representative", "rep", "operator", "associate", "specialist", "adviser", "advisor",
    "member", "personnel", "borrower", "purser", "fighter", "guy", "lady", "parent",
    "prisoner", "inmate", "detainee", "arrestee", "defendant", "complainant", "dispatcher", "individual", "male", "female",
}
_RANKS = {"captain", "lieutenant", "chief", "pilot", "copilot"}
_INDEFINITE = {"someone", "somebody", "one", "another"}
_NOT_NAMES = {"reporter", "individual (unidentified)"}
_TITLES = _POLICE_NOUNS | _FEMALE_TITLES | _MALE_TITLES | {"dr", "doctor", "nurse", "captain",
                                                           "lieutenant", "chief", "judge",
                                                           "sgt", "lt", "det", "capt", "cpl", "ofc", "insp", "po"}


def infer_gender(label: str) -> str | None:
    """Return 'male', 'female', or None when the label does not say."""
    words = [w.strip(".,").lower() for w in label.split()]
    for female, male in (
        (_FEMALE_TITLES, _MALE_TITLES),
        (_FEMALE_NOUNS, _MALE_NOUNS),
        (FEMALE_FIRST_NAMES, MALE_FIRST_NAMES),
    ):
        if any(w in female for w in words):
            return "female"
        if any(w in male for w in words):
            return "male"
    return None


def describe(noun: Token) -> str:
    """ "the security guard" for "a tall security guard"."""
    parts = [c.text for c in noun.lefts if c.dep_ == "compound"] + [noun.text]
    return " ".join(["the", *parts]).lower()


class ReferentTracker:
    """Follows who has been mentioned, sentence by sentence."""

    def __init__(self, entities: list[str]):
        self._names = [e for e in entities if e and e.lower() not in _NOT_NAMES and e[0].isupper()]
        self._mentioned: list[str | None] = []  # None: someone who cannot be named or described
        self._last_group: str | None = None    # "police" | "other"
        self._gender: dict[str, str] = {}
        self._ambiguous: set[str] = set()      # "the man" when there are two of them
        self._read: Doc | None = None
        self.verbatim = False                  # Give the narrator's word if nobody fits
        self.hedges: dict[int, str] = {}       # Words the narrative marks: "alleged" before token 12

    def full_name(self, name: str) -> str | None:
        """The one known person this name can mean: "Paul" is Paul Whitaker."""
        words = [w for w in re.findall(r"[\w'’-]+", name) if w.lower() not in _TITLES]
        if not words:
            return None
        owners = [n for n in self._names if set(words) <= set(re.findall(r"[\w'’-]+", n))]
        return owners[0] if len(owners) == 1 else None

    def resolve_singular(self, pronoun: Token) -> str | None:
        """Resolve he/she/him/her to a person, or None if there is no single candidate."""
        self._learn(pronoun.doc)
        gender = "female" if pronoun.lower_ in FEMALE_PRONOUNS else "male"
        excluded = self._clause_subject(pronoun)
        before = pronoun.doc[pronoun.sent.start:pronoun.i]

        def candidates(people: list[str | None]) -> set[str | None]:
            return {
                p for p in people
                if p is None or (p != excluded and self._gender_of(p) in (gender, None))
            }

        here = candidates(self._people_in(before))
        if len(here) == 1 and (person := next(iter(here))) and self._gender_of(person) == gender:
            return person
        everyone = here | candidates(self._mentioned)
        return everyone.pop() if len(everyone) == 1 else None

    def resolve_plural(self, pronoun: Token) -> str | None:
        """Resolve they to 'Officers' when police are the last group mentioned."""
        group = self._group_in(pronoun.doc[pronoun.sent.start:pronoun.i]) or self._last_group
        return "Officers" if group == "police" else None

    def finish_sentence(self, sent: Span) -> None:
        """Record who was mentioned. Call after resolving the sentence's pronouns."""
        self._learn(sent.doc)
        people = self._people_in(sent)
        self._mentioned += [p for p in people if p not in self._mentioned]
        self._last_group = self._group_in(sent) or self._last_group

    # -- who is mentioned ----------------------------------------------------

    def _people_in(self, span: Span) -> list[str | None]:
        return [p for t in span if (p := self._person_at(t)) != ""]

    def _person_at(self, token: Token) -> str | None:
        """The person ``token`` mentions, None for one we cannot name, "" for nobody."""
        if is_quoted(token):
            return ""
        if token.pos_ == "PROPN":
            return self._named_at(token)
        if token.lower_ in _INDEFINITE and token.dep_ in {"nsubj", "nsubjpass", "dobj", "pobj"}:
            return None
        if token.pos_ != "NOUN" or token.lemma_.lower() not in PERSON_NOUNS:
            return ""
        # "My neighbor, Marcus Johnson" and "a woman named Patricia Chen"
        # introduce a name; they are not a second person.
        # "Smith's partner" is.
        if any(t.pos_ == "PROPN" for c in token.children if c.dep_ in {"appos", "acl", "compound"}
               for t in c.subtree if t.dep_ in {"appos", "oprd", "compound"}):
            return ""
        if token.dep_ in {"appos", "attr", "compound"}:
            return ""
        if token.dep_ == "pobj" and token.head.lower_ == "as":
            return ""  # "I work as a bus driver"
        if token.lower_ == "guard" and token.head.lower_ == "off":
            return ""  # "It caught me off guard"
        if token.tag_ == "NNS" or token.lower_ in {"police", "people"}:
            return ""
        if any(c.dep_ == "poss" for c in token.children):
            owner = next(c for c in token.children if c.dep_ == "poss")
            return f"Reporter's {token.lower_}" if owner.lower_ == "my" else None
        name = describe(token)
        return None if name in self._ambiguous else name

    def _named_at(self, token: Token) -> str | None:
        # Read a name once, at its last word: "Marcus Johnson" is one mention.
        following = token.nbor(1) if token.i + 1 < len(token.doc) else None
        if following is not None and following.pos_ == "PROPN" and following.head.i >= token.i:
            return ""
        start = token.i
        while start > 0 and token.doc[start - 1].pos_ == "PROPN":
            start -= 1
        words = [t.text for t in token.doc[start:token.i + 1]]
        known = {w for n in self._names for w in re.findall(r"[\w'’-]+", n)}
        words = [w for w in words if w in known]
        if not words:
            # "Captain agreed": somebody, though not by name. A street or a company is nobody.
            return None if token.lemma_.lower() in PERSON_NOUNS | _RANKS else ""
        return self.full_name(" ".join(words))

    def _clause_subject(self, pronoun: Token) -> str | None:
        """Who does the action, when the pronoun is on its receiving end."""
        if pronoun.dep_ in {"nsubj", "nsubjpass", "poss"}:
            return None
        verb = pronoun.head
        while verb.pos_ not in {"VERB", "AUX"} and verb.head.i != verb.i:
            verb = verb.head
        actor = subject(verb)
        if actor is None or actor.i == pronoun.i:
            return None
        if actor.lower_ in _PERSONAL:
            return self.resolve_singular(actor)
        return self.person_of(actor)

    def person_of(self, noun: Token) -> str | None:
        """The one person a noun phrase stands for."""
        found = self._person_at(noun)
        return found or self.full_name(noun_phrase(noun))

    # -- gender --------------------------------------------------------------

    def _gender_of(self, person: str) -> str | None:
        return self._gender.get(person) or infer_gender(person)

    def _learn(self, doc: Doc) -> None:
        """What the text itself says: "my sister, Laura", "Mr. Pike", "another man"."""
        if self._read is doc:
            return
        self._read = doc
        introduced: set[str] = set()
        for token in doc:
            word = token.lemma_.lower()
            gender = infer_gender(token.text)
            if token.pos_ == "PROPN" and token.lower_.rstrip(".") in _MALE_TITLES | _FEMALE_TITLES:
                following = [t.text for t in doc[token.i + 1:token.i + 4] if t.pos_ == "PROPN"]
                name = self.full_name(" ".join(following)) if following else None
                if name and gender:
                    self._gender[name] = gender
                continue
            if token.pos_ != "NOUN" or word not in PERSON_NOUNS:
                continue
            name = self.full_name(noun_phrase(token))
            if name and gender:
                self._gender[name] = gender
            # "The cyclist was a young woman"
            if token.dep_ == "attr" and gender and token.head.lemma_ == "be":
                who = subject(token.head)
                if who is not None and who.pos_ in {"NOUN", "PROPN"}:
                    self._gender[self.full_name(who.text) or describe(who)] = gender
            # A second "a man", or "another man": "the man" no longer says which.
            if name or token.tag_ == "NNS" or token.dep_ in {"attr", "appos"} or is_quoted(token):
                continue
            determiner = {c.lower_ for c in token.lefts if c.dep_ in {"det", "amod", "nummod"}}
            label = describe(token)
            if determiner & {"a", "an", "another", "one", "other", "second"}:
                if label in introduced or determiner & {"another", "other", "second"}:
                    self._ambiguous.add(label)
                introduced.add(label)

    def _group_in(self, span: Span) -> str | None:
        group = None
        for token in span:
            if token.dep_ == "compound" or token.head.lower_ == "as":
                continue  # "a police report", "posing as the police"
            if token.tag_ in {"NNS", "NNPS"} or token.lower_ in {"police", "people"}:
                lemma = token.lemma_.lower()
                if lemma in _POLICE_NOUNS or lemma.rstrip("s") in _POLICE_NOUNS:
                    group = "police"
                elif lemma in PERSON_NOUNS:
                    group = "other"
        named_officers = [
            n for n in self._names
            if n.split()[0].lower() in _POLICE_NOUNS and self._mentions(span.text, n)
        ]
        return "police" if group is None and len(named_officers) > 1 else group

    @staticmethod
    def _mentions(text: str, name: str) -> bool:
        return re.search(rf"\b{re.escape(name.split()[-1])}\b", text) is not None
