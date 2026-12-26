"""
Organizations, places, dates, vehicles and descriptions in a narrative.

Used for the details of a report (see ntnrt/nlp/clean_report.py). Each one gets

- a label for the reader: "Hospital 1", "Place 1", "[Date 1]";
- a stand-in for the analysis, which must still see that a hospital is a hospital:
  "Miami Valley Hospital" -> "Brookdale Hospital" -> "Hospital 1".

All dates and weekdays move by the same number of days, so the days between two of them stay right.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cached_property
from itertools import count, product
from typing import TYPE_CHECKING

from ntnrt.nlp.proper_names import (
    FIRST_NAMES,
    SURNAMES,
    Verdict,
    is_company,
    is_english,
    is_made_up,
    is_place_here,
    is_place_name,
    judge_like_a_place,
    just_before,
    starts_sentence,
    verb_after,
)
from ntnrt.nlp.spacy_loader import get_nlp, text_of

if TYPE_CHECKING:
    from spacy.tokens import Doc

ORGANIZATION, PLACE, DATE, VEHICLE, DESCRIPTION = "organization", "place", "date", "vehicle", "description"

_CAP = r"(?:(?:St|Mt|Ft|Dr|Bros|(?:[A-Z]\.)*[A-Z])\.|[A-Z][\w'’&-]*)"
_NAME = rf"{_CAP}(?:[ ](?:(?:of|and|&|the|for)[ ])?{_CAP}){{0,5}}"

# What kind of organization, by its last words. The label says it: "Hospital 1"
_ORGANIZATIONS = {
    "Hospital": r"Hospital|Medical Center|Medical Centre|Infirmary",
    "Clinic": r"Clinic|Urgent Care|Health Center|Health Centre",
    "School": r"(?:High |Middle |Elementary |Primary |Secondary )?School|Academy|Elementary|Kindergarten|Preschool",
    "College": r"College",
    "University": r"University",
    "Police department": r"Police Department|Police Dept\.?|Police|PD|Sheriff['’]s (?:Office|Department)|Constabulary",
    "Court": r"(?:Municipal|District|Superior|Supreme|High|Circuit|Family|Appeals|Magistrates['’]?) Court",
    "Church": r"Church|Chapel|Mosque|Synagogue|Temple",
    "Bank": r"Bank|Credit Union",
    "Hotel": r"Hotel|Motel|Inn",
    "Restaurant": r"Restaurant|Diner|Cafe|Café|Grill|Pizzeria|Bistro|Steakhouse|Bakery|Coffee",
    "Bar": r"Bar|Pub|Tavern|Nightclub",
    "Store": r"Store|Supermarket|Pharmacy|Grocery|Shop|Market",
    "Company": (
        r"(?:(?:&|and)[ ])?Co(?![\w-])\.?(?:,?[ ](?:Inc|Ltd)\b\.?)?|Bros\.?|LLP|PLLC|"
        r"Inc\.?|LLC|Ltd\.?|Corp\.?|Corporation|Company|Logistics|Industries|Services|Solutions|Holdings|Systems|"
        r"Enterprises|Partners|Motors|Insurance|Airlines|Properties|Management|Realty|Apartments|Construction|Renovations?|Remodeling|Contractors|Contracting|Builders|"
        r"Security|Consulting|Technologies|Group|Associates|Finance|Financial|"
        r"Trucking|Freight|Towing|Plumbing|Roofing|Landscaping|Electronics|Optics|Rentals|Staffing|Wireless|Telecom|"
        r"(?:(?<=Honda )|(?<=Toyota )|(?<=Volkswagen )|(?<=Ford )|(?<=Motor ))Credit"
    ),
    "Branch": r"(?:branch|location)",
    "Organization": r"Foundation|Association|Society|Institute|Agency|Union|Council|Authority|Nursing Home|Care Home|Bureau",
}
_ORGANIZATION_WORDS = "|".join(_ORGANIZATIONS.values())
_ORGANIZATION = re.compile(rf"\b(?:[Tt]he[ ])?(?P<name>{_NAME})[ ](?P<what>{_ORGANIZATION_WORDS})(?!\w)")
# "I called Acme Co. He hung up": here the period ends the sentence too
_ENDS_SENTENCE = re.compile(
    r"\.(?=[\"”']?(?:\s*$|\s*\n|[ ](?:I|He|She|They|We|It|You|The|A|An|My|His|Her|Their|Our|This|That|These|Those|There|When|Then|"
    r"After|Before|But|And|So|On|In|At|If|Later|Now)\b))"
)
_OF = re.compile(rf"\b(?:[Tt]he[ ])?(?P<what>University|College|Bank|Church|School|Hospital|City|Town|County)[ ]of[ ](?P<name>{_CAP}(?:[ ]{_CAP}){{0,3}})")
_BOARD = re.compile(
    rf"\b(?:[Tt]he[ ])?(?P<name>(?:{_CAP}[ ]){{0,3}}?)(?P<what>Board|Department|Bureau|Office|Ministry)[ ]of[ ]{_CAP}(?:[ ](?:and[ ])?{_CAP}){{0,3}}"
)
_GLUED = re.compile(r"\b(?P<name>[A-Z][a-z]+(?:[A-Z][a-z]+)+)(?!\w)(?P<rest>(?:[ ][A-Z][\w'’&-]*){0,3})")
_EMPLOYER = re.compile(
    rf"\b(?:work|works|worked|working|employed|job|interview|shift)[ ](?:for|at|by|with)[ ](?P<name>{_CAP}(?:[ ](?:(?:and|&)[ ])?{_CAP}){{0,3}})"
)
# Words that name nothing by themselves: "the Emergency Department", "Human Resources"
_GENERIC = {
    "the", "a", "an", "my", "his", "her", "their", "our", "your", "this", "that", "at", "in", "on", "to", "from", "of", "and", "for",
    "with", "by", "near", "when", "while", "after", "before", "then", "but", "if", "so", "because", "as", "i", "we", "he", "she",
    "they", "it", "there", "outside", "inside", "local", "city", "town", "county", "state", "general", "high", "middle", "elementary",
    "primary", "public", "private", "main", "emergency", "human", "resources", "internal", "affairs", "customer", "social",
    "security", "health", "medical", "police", "department", "office", "grocery", "coffee", "night", "day", "new", "old", "north",
    "south", "east", "west", "child", "protective", "legal", "community", "university", "college", "school", "hospital", "first",
    "officer", "officers", "deputy", "sergeant", "detective", "chief", "captain", "later", "yesterday", "today", "adult", "federal",
}
_TITLE_BEFORE = re.compile(
    r"\b(?:Officers?|Deputy|Deputies|Sergeant|Sgt\.?|Detective|Lieutenant|Lt\.?|Captain|Chief|Sheriff|Trooper|Agent|Doctor|Dr\.?|"
    r"Nurse|Judge|Mr\.?|Mrs\.?|Ms\.?|Miss|Professor|Attorney|Coach|Director)[ ]$", re.IGNORECASE
)

# "A guy who goes by "HonestTom"" is no company
_GOES_BY = re.compile(r"\b(?:(?:goes|go|went|going) by|known as|nicknamed|(?:user ?|screen )name(?: is| was)?),?[ ][\"“'‘]?$", re.IGNORECASE)

_STREET = (
    r"Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Lane|Ln\.?|Court|Parkway|Pkwy\.?|Highway|Hwy\.?|"
    r"Way|Terrace|Circle|Alley|Pike|Crescent"
)
_AREA = (
    r"Park|Mall|Square|Plaza|Bridge|Station|Lake|River|Creek|Beach|Airport|Heights|County|Library|Courthouse|"
    r"Jail|Prison|Stadium|Cemetery|Garage|Tunnel|Trail|Village|Shopping Center"
)
_ADDRESS = re.compile(
    rf"\b(?:(?P<house>\d{{1,5}}[A-Za-z]?)[ ])?(?P<name>(?:{_CAP}[ ]|\d{{1,3}}(?:st|nd|rd|th)[ ]){{1,3}}?)(?P<what>{_STREET})(?!\w)"
)
_AREA_NAME = re.compile(rf"\b(?:[Tt]he[ ])?(?P<name>{_CAP}(?:[ ]{_CAP}){{0,2}})[ ](?P<what>{_AREA})(?!\w)")
_ROUTE = re.compile(r"\b(?:Interstate|Route|Highway|I)[ -]\d{1,4}\b")
_NUMBERED = r"\d{1,3}(?:st|nd|rd|th)"
_CORNER = re.compile(rf"\b(?:corner|intersection|junction) of (?P<name>(?:{_CAP}(?:[ ]{_CAP})?|{_NUMBERED})[ ](?:and|&)[ ](?:{_CAP}|{_NUMBERED})(?:[ ](?:{_STREET}))?)")
_PLACE_NAME = re.compile(rf"\b(?P<name>{_CAP}(?:[ ]{_CAP}){{0,2}})(?P<state>,[ ](?:[A-Z][a-z]+(?:[ ][A-Z][a-z]+)?|[A-Z]{{2}})\b(?:[ ]\d{{5}}(?:-\d{{4}})?\b)?)?")

COLOR = r"black|white|red|blue|green|gr[ae]y|silver|gold|golden|brown|tan|beige|yellow|orange|purple|maroon|dark|light|navy"
MAKE = (
    r"Acura|Audi|BMW|Buick|Cadillac|Chevrolet|Chevy|Chrysler|Dodge|Fiat|Ford|GMC|Honda|Hyundai|Infiniti|Jaguar|Jeep|Kia|"
    r"Land Rover|Range Rover|Lexus|Lincoln|Mazda|Mercedes(?:-Benz)?|Mercury|Mini Cooper|Mitsubishi|Nissan|Peugeot|Pontiac|"
    r"Porsche|Ram|Renault|Saab|Saturn|Skoda|Subaru|Suzuki|Tesla|Toyota|Vauxhall|Volkswagen|VW|Volvo|Harley(?:-Davidson)?|Yamaha|Kawasaki"
)
_BODY = r"sedan|SUV|pickup(?: truck)?|truck|van|minivan|car|coupe|hatchback|motorcycle|motorbike|wagon|convertible"
_VEHICLE = re.compile(
    rf"\b(?P<article>(?:an?|the|A|An|The)[ ])?(?P<look>(?:(?:{COLOR})[ ]){{0,2}}(?:(?:19|20)\d\d[ ])?(?:(?:{COLOR})[ ]){{0,2}})"
    rf"(?:(?P<make>{MAKE})(?P<model>(?:[ ](?:[A-Z][\w-]*|\d{{3}}\w*)){{0,2}})(?P<body>[ ](?:{_BODY}))?|(?P<plain>{_BODY}))\b"
)

_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)"
_DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}}-\d{{2}}-\d{{2}})(?!\d)"
    rf"|(?P<numeric>\d{{1,2}}(?P<sign>[/-])\d{{1,2}}(?P=sign)(?:\d{{4}}|\d{{2}}))(?![\d/-])"
    rf"|(?P<m1>{_MONTH})\.?[ ](?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?!\d|:)(?:,?[ ](?P<y1>(?:19|20)\d\d))?"
    rf"|(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?[ ](?:of[ ])?(?P<m2>{_MONTH})(?:,?[ ](?P<y2>(?:19|20)\d\d))?"
    rf"|(?P<m3>{_MONTH}),?[ ](?:of[ ])?(?P<y3>(?:19|20)\d\d))\b", re.IGNORECASE
)
# "in March"; a capital alone is not enough for "May"
_MONTH_ALONE = re.compile(
    r"\b(?:January|February|March|April|June|July|August|September|October|November|December)\b"
    r"|(?<=\b[Ii]n )May\b|(?<=\b[Ss]ince )May\b|(?<=\bof )May\b|(?<=\b[Ll]ast )May\b"
)
_YEAR = re.compile(rf"\b(?:in|since|until|from|during|by|of|summer|winter|spring|fall|autumn)[ ](?P<year>(?:19|20)\d\d)\b(?!-|[ ](?:{MAKE})\b)", re.IGNORECASE)
_TIME = re.compile(
    r"(?<![\d:T])(?:(?P<h>\d{1,2}):(?P<m>\d{2})(?::\d{2})?(?!\d)(?:[ ]?(?P<half>[AaPp](?:[Mm]\b|\.[Mm]\.)))?"
    r"|(?P<h2>\d{1,2})[ ]?(?P<half2>[AaPp](?:[Mm]\b|\.[Mm]\.))|(?P<military>[012]\d[0-5]\d)(?=[ ](?:hours|hrs)\b))"
)
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_WEEKDAY = re.compile(rf"\b(?:{'|'.join(_DAYS)})(?=s?\b)", re.IGNORECASE)
_DAYS_LATER = 3  # How far a weekday moves
_ISO_TIME = re.compile(r"\bT(\d\d):(\d\d)(?::\d\d)?\b")

_LOOKS = (
    r"tall|short|heavyset|heavy-set|skinny|slim|thin|slender|overweight|muscular|stocky|bald|balding|blonde?|brunette|"
    r"red-?haired|redheaded|(?:dark|light|gr[ae]y|white|black|brown|long|short|curly)-haired|bearded|tattooed|elderly|middle-aged|"
    r"Black|White|Hispanic|Latino|Latina|Asian|African[- ]American|Caucasian|Native American|Middle Eastern|(?:light|dark)-skinned"
)
WHO = (
    r"officers?|deput(?:y|ies)|cops?|man|men|woman|women|guys?|boys?|girls?|males?|females?|persons?|lady|ladies|gentleman|"
    r"nurse|doctor|guard|manager|employee|driver|teenager|kid|clerk|cashier|teacher|neighbou?r|trooper|sergeant|detective|customer|stranger"
)
_FEATURE = (
    r"tattoos?|scars?|beard|mustache|moustache|ponytail|accent|hair|glasses|piercings?|goatee|limp|birthmark|build|eyes|dreadlocks|braids"
)
_CLOTHES = r"hoodie|jacket|shirt|t-shirt|hat|cap|coat|jeans|suit|dress|mask|sweater|sweatshirt|vest|boots|sneakers|shorts|bandana"
_DESCRIPTIONS = [
    ("age", re.compile(r"\b\d{1,3}[- ]years?[- ]olds?\b|(?<=\baged )\d{1,3}\b|(?<=\bage )\d{1,3}\b", re.IGNORECASE)),
    ("age", re.compile(r"\bin (?:his|her|their) (?:early |mid |late |mid-)?(?:\d0s|twenties|thirties|forties|fifties|sixties|seventies)\b")),
    ("height", re.compile(r"\b\d['’′][ ]?\d{1,2}(?:[\"”″]|(?=\W))|\b\d (?:feet|foot|ft)(?: \d{1,2}(?: inches| in\b)?)?(?: tall)?\b")),
    ("looks", re.compile(rf"\b(?:{_LOOKS})(?:(?:, | and |, and | )(?:{_LOOKS}))*(?= (?:police |security )?(?:{WHO})\b)")),
    ("looks", re.compile(rf"\b(?<=with )(?!my |our |your )(?:(?:an?|his|her|their) )?(?:[\w-]+,? ){{0,3}}?(?:{_FEATURE})\b(?! (?:closed|shut|open|wide)\b)(?: on (?:his|her|their|the) (?:\w+ )?\w+)?")),
    ("clothes", re.compile(rf"\b(?<=wearing )(?:an? )?(?:[\w-]+ ){{0,3}}?(?:{_CLOTHES})\b(?: and (?:an? )?(?:[\w-]+ ){{0,2}}?(?:{_CLOTHES})\b)?")),
]

# Stand-ins. None of them may occur in the narrative
_ORGANIZATION_NAMES = ["Brookdale", "Fairmont", "Ridgeview", "Lakemont", "Northgate", "Westbrook", "Eastgate", "Stonebridge", "Glenwood", "Oakridge"]
_STREET_NAMES = ["Alder", "Cypress", "Juniper", "Magnolia", "Hawthorn", "Linden", "Hickory", "Mulberry", "Poplar", "Sycamore"]
_CITY_NAMES = ["Cleveland", "Denver", "Seattle", "Portland", "Atlanta", "Dallas", "Houston", "Phoenix", "Boston", "Chicago"]
_VEHICLE_NAMES = ["Corolla", "Civic", "Camry", "Accord", "Jetta", "Passat", "Sentra", "Altima", "Elantra", "Sonata"]
_DESCRIPTION_WORDS = ["lanky", "burly", "wiry", "gaunt", "portly", "ruddy", "freckled", "dimpled", "willowy", "brawny"]


@dataclass
class Thing:
    """One place in the text that names something other than a person or a number."""

    start: int
    end: int
    kind: str
    type: str        # hospital, street, make and model, age, ...
    key: str         # The same key is the same thing
    noun: str        # What the label says: "Hospital"
    tail: str = ""   # Kept in the stand-in, so that the analysis knows what it is: "Hospital"
    stand_in: str = ""
    label: str = ""


def _overlaps(start: int, end: int, others: list[Thing]) -> bool:
    return any(t.start < end and start < t.end for t in others)


def find_named(doc: Doc) -> list[Thing]:
    """Organizations and places whose own words say so. No part of them is a person's name."""
    text = text_of(doc)
    found: list[Thing] = []

    def add(start: int, end: int, kind: str, type_: str, name: str, noun: str, tail: str = "") -> None:
        if not _overlaps(start, end, found):
            found.append(Thing(start, end, kind, type_, re.sub(r"^the ", "", name.lower()), noun, tail))

    for pattern in (_OF, _ORGANIZATION):
        for match in _one_by_one(pattern, text):
            start = _without_generic_start(text, match.start("name"), match.end("name")) if pattern is _ORGANIZATION else match.start()
            what = match["what"]
            if start is None or _is_a_person(doc, start, match):
                continue
            if pattern is _OF:
                if what in {"City", "Town", "County"}:
                    add(match.start(), match.end(), PLACE, what.lower(), match.group(), "Place")
                    continue
                noun = what
            else:
                noun = next((n for n, words in _ORGANIZATIONS.items() if re.fullmatch(words, what)), "Company")  # "Honda Credit"
                # The article goes with the name: "of the Dayton Police" -> "of Police department 1"
                if start == match.start("name"):
                    start = match.start()
            end, called = match.end(), text[start : match.end()]
            if re.search(r"\bCo\b[^&]*$", what):  # One company with "Riverside Furniture Company"
                called, what = f"{called.removesuffix(what)}Company", "Company"
            if text[end - 1] == "." and _ENDS_SENTENCE.match(text, end - 1):
                end, what = end - 1, what.removesuffix(".")
            add(start, end, ORGANIZATION, noun.lower(), called, noun, what if pattern is _ORGANIZATION else noun)
    for match in _BOARD.finditer(text):
        add(*match.span(), ORGANIZATION, "organization", match.group(), "Organization", "Agency")
    for match in _GLUED.finditer(text):
        if not is_made_up(match["name"]) or _TITLE_BEFORE.search(text[: match.start()]) or _GOES_BY.search(text[: match.start()]):
            continue
        # "HomeNest Deliveries", but not "HomeNest Officer Marsh"
        last = match.end("name")
        for word in re.finditer(r"[ ](\S+)", match["rest"]):
            if word[1].lower() in _GENERIC | FIRST_NAMES | SURNAMES:
                break
            last = match.start("rest") + word.end()
        company = re.sub(r"['’]s$", "", text[match.start() : last])
        whole = next((t for t in found if t.kind == ORGANIZATION and t.key.startswith(f"{company.lower()} ")), None)
        if whole:  # "SoleQuest" after "SoleQuest Inc."
            add(match.start(), match.start() + len(company), ORGANIZATION, whole.type, whole.key, whole.noun, whole.tail)
            continue
        # "HomeNest" and "HomeNest Deliveries" are one company
        add(match.start(), match.start() + len(company), ORGANIZATION, "company", match["name"], "Company", "Company")
    for match in _ADDRESS.finditer(text):
        name = _without_generic_start(text, match.start("name"), match.end("name") - 1, numbered=True)
        if name is None or _is_a_person(doc, name, match) or (match["house"] is None and re.search(r"\b(?:St|Dr)\.? $", just_before(text, name))):
            continue
        start = match.start() if name == match.start("name") else name
        add(start, match.end(), PLACE, "address" if match["house"] and start == match.start() else "street",
            text[name : match.end()], "Place", "Street")
    # "1455 Lakewood Boulevard, Suite 4B, Denver" and "Charlotte, NC 28202"
    for address in [t for t in found if t.kind == PLACE]:
        after = re.compile(rf"(?:,?[ ](?:Suite|Ste\.?|Unit|Apartment|Apt\.?|Floor|#)[ ]?#?\w+)?,[ ](?P<city>{_CAP}(?:[ ]{_CAP}){{0,2}})").match(text, address.end)
        if after and is_place_name(after["city"]) and verb_after(text, after.end("city")) is None:
            _add_city(text, *after.span("city"), add)
    for match in re.finditer(rf"\b{_CAP}(?:[ ]{_CAP}){{0,2}}(?=,[ ][A-Z]{{2}}[ ]\d{{5}}\b)", text):
        if is_place_name(match.group()):
            _add_city(text, *match.span(), add)
    for match in _AREA_NAME.finditer(text):
        begin = _without_generic_start(text, match.start("name"), match.end("name"))
        if begin is None or _is_a_person(doc, begin, match):
            continue
        start = match.start() if begin == match.start("name") else begin
        add(start, match.end(), PLACE, match["what"].lower(), text[start : match.end()], "Place", match["what"])
    for match in _ROUTE.finditer(text):
        add(*match.span(), PLACE, "road", match.group(), "Place", "Street")
    for match in _CORNER.finditer(text):
        add(*match.span("name"), PLACE, "corner", match["name"], "Place", "Street")
    _add_known_again(text, found, add, people_known=False)
    return sorted(found, key=lambda t: t.start)


def _add_city(text: str, start: int, end: int, add: Callable[..., None]) -> None:
    """The city of an address, with its state."""
    state = re.compile(r",[ ](?P<state>[A-Z]{2}|[A-Z][a-z]+(?:[ ][A-Z][a-z]+)?)\b(?:[ ]\d{5}(?:-\d{4})?\b)?").match(text, end)
    whole = state.end() if state and (state["state"].isupper() or is_place_name(state["state"])) else end
    add(start, whole, PLACE, "city or region", text[start:end].removesuffix(" City"), "Place")


def _one_by_one(pattern: re.Pattern[str], text: str) -> Iterator[re.Match[str]]:
    """"Lakeside Hospital and Mayo Clinic" are two."""
    position = 0
    while match := pattern.search(text, position):
        both = re.search(rf"\b(?:{_ORGANIZATION_WORDS})(?=,? (?:and|&) )", match["name"])
        first = pattern.search(text, match.start(), match.start("name") + both.end()) if both else None
        match = first or match
        yield match
        position = match.end()


def _without_generic_start(text: str, start: int, end: int, *, numbered: bool = False) -> int | None:
    """"At Roosevelt High" is Roosevelt; "The Emergency" is nothing in particular."""
    if owner := re.match(r"([A-Z][\w'’-]+)(?: [A-Z][\w'’.-]+)+ (?:of|for|and) (?=[A-Z])", text[start:end]):
        if owner[1].lower() in FIRST_NAMES and owner.group().split()[-2].lower() not in _GENERIC and not is_place_name(owner[1]):
            start += owner.end()  # "Sal Moretti of Moretti & Sons Plumbing"
    words = list(re.finditer(r"\S+", text[start:end]))
    while words and not text.startswith(" &", start + words[0].end()) and (words[0].group().lower().rstrip(".") in _GENERIC - {"north", "south", "east", "west", "new", "old", "st"}
                     or (len(words) > 1 and starts_sentence(text, start + words[0].start()) and _only_starts(words[0].group())
                         and not _said_elsewhere(text, f"{words[0].group()} {words[1].group()}"))):
        words.pop(0)
    if not words or (not numbered and all(w.group().lower().rstrip(".") in _GENERIC for w in words)):
        return None
    return start + words[0].start()


def _said_elsewhere(text: str, words: str) -> bool:
    """"Lone Star Towing came", and later "I called Lone Star": the capital is a part of the name."""
    return any(not starts_sentence(text, m.start()) for m in re.finditer(rf"\b{re.escape(words)}\b", text))


def _only_starts(word: str) -> bool:
    """"Outside Rosie's Diner": the capital only starts the sentence."""
    lower = word.lower()
    return is_english(lower) and lower not in FIRST_NAMES and lower not in SURNAMES and not is_place_name(lower)


def _is_a_person(doc: Doc, start: int, match: re.Match[str]) -> bool:
    """"Officer Daniel Church" and "Paul Street hit me" are people."""
    text = text_of(doc)
    if _TITLE_BEFORE.search(just_before(text, start)):
        return True
    words = text[start : match.end()].split()
    if len(words) > 2 and words[-3].lower() in {"manager", "supervisor", "coordinator", "assistant", "technician"} and words[-2].lower() in FIRST_NAMES:
        return True  # "Maintenance Manager Gerald Pike"
    if len(words) != 2 or words[0].lower() not in FIRST_NAMES or words[1].lower() not in SURNAMES:
        return False
    return judge_like_a_place(doc, start, match.end()) is not Verdict.OTHER


def find_things(doc: Doc, named: list[Thing], names: list[tuple[int, int]]) -> list[Thing]:
    """Everything else, outside the ``named`` ones and the ``names`` of people."""
    text = text_of(doc)
    found = list(named)

    def add(start: int, end: int, kind: str, type_: str, key: str, noun: str, tail: str = "") -> None:
        if start < end and not _overlaps(start, end, found) and not any(s < end and start < e for s, e in names):
            found.append(Thing(start, end, kind, type_, key, noun, tail))

    for match in _DATE.finditer(text):
        when = _read_date(match)
        if when and (when[0] == 0 or 1900 <= when[0] <= 2070):  # Others are misread in a scan
            add(*match.span(), DATE, "date", str(when), "[Date")
    for match in _YEAR.finditer(text):
        add(*match.span("year"), DATE, "date", str((int(match["year"]), 0, 0)), "[Date")
    for match in _MONTH_ALONE.finditer(text):
        if match.group() not in {"April", "June", "August"} or re.search(r"\b(?:in|since|until|of|last|next|during|early|late|mid) $", text[: match.start()], re.IGNORECASE):
            add(*match.span(), DATE, "date", str((0, _month(match.group()), 0)), "[Date")
    for match in _WEEKDAY.finditer(text):
        add(*match.span(), DATE, "weekday", match.group().lower(), "[Weekday")
    for match in _TIME.finditer(text):
        if (minutes := _read_time(match)) is not None:
            add(*match.span(), DATE, "time", str(minutes), "[Time")
    for type_, pattern in _DESCRIPTIONS:
        for match in pattern.finditer(text):
            add(*match.span(), DESCRIPTION, type_, match.group().lower(), "[Description")
    # "In Dayton Officer Marsh left": neither his title nor his name is a part of the place or the car
    without_names = text
    for start, end in names:
        title = _TITLE_BEFORE.search(text, max(0, start - 200), start)  # Its place in the whole text counts
        start = title.start() if title else start
        without_names = without_names[:start] + "x" * (end - start) + without_names[end:]
    for match in _VEHICLE.finditer(without_names):
        if match["plain"] and not match["look"]:
            continue
        # "Lincoln said": a make alone is no vehicle, "a Lincoln" and "Honda Civic" are
        if match["make"] and not (match["look"] or match["article"] or match["model"] or match["body"]) and not re.search(
            r"\b(?:my|his|her|their|our) $", text[: match.start()]
        ):
            continue
        key = " ".join((match["make"] or match["plain"] or "").lower().split()) + (match["model"] or "").lower()
        add(*match.span(), VEHICLE, "vehicle", key or match.group().lower(), "Vehicle")
    for match in _EMPLOYER.finditer(text):
        first = match["name"].split()[0].lower()
        if first in FIRST_NAMES or first in _GENERIC or (" " not in match["name"] and (first in SURNAMES or is_english(first))):
            continue
        add(*match.span("name"), ORGANIZATION, "company", match["name"].lower(), "Company")
    for entity in doc.ents:
        # "Walmart", "the Target"
        if entity.label_ == "ORG" and is_company(entity.text):
            add(entity.start_char, entity.end_char, ORGANIZATION, "company", entity.text.lower(), "Company")
    for match in re.finditer(r"\b[A-Z][\w'’-]*[a-z]\b", text):
        if is_company(match.group()) and not is_english(match.group().lower()):
            add(*match.span(), ORGANIZATION, "company", match.group().lower(), "Company")
    for match in _PLACE_NAME.finditer(without_names):
        _add_place(doc, match, add)
    _add_known_again(text, found, add)
    return sorted(found, key=lambda t: t.start)


def _add_place(doc: Doc, match: re.Match[str], add: Callable[..., None]) -> None:
    """Cities, states and countries, from the list of places and from what stands around them."""
    text = text_of(doc)
    state = match["state"]
    start, end = match.span("name")
    words = list(re.finditer(r"\S+", match["name"]))
    while words:
        name = text[start + words[0].start() : end]
        if is_place_name(name) and name.lower() not in _MONTHS:
            break
        words.pop(0)
    if not words:
        return
    start += words[0].start()
    if _TITLE_BEFORE.search(just_before(text, start)):
        return
    state = re.sub(r" [\d-]+$", "", state[2:]) if state else ""
    region = bool(state) and (is_place_name(state) or state.isupper())
    known = name.lower() in FIRST_NAMES or name.lower() in SURNAMES or is_english(name.lower())
    if known and not region and not is_place_here(doc, start, end):
        return
    whole = match.end() if region else end
    add(start, whole, PLACE, "city or region", name.lower().removesuffix(" city"), "Place")


def _without_last_word(company: Thing) -> list[str]:
    """"Lone Star" for "Lone Star Towing", but not "Daniel Marsh" or "Elm Street"."""
    name = company.key.removesuffix(f" {company.tail.lower()}")
    words = name.split()
    if (
        name == company.key or len(words) != 2 or set(words) & _GENERIC or words[0] in FIRST_NAMES
        or is_place_name(name)
        # "Riverside Furniture" is no place, although "Riverside" is one
        or (is_place_name(words[0]) and (not is_english(words[1]) or words[1] in SURNAMES)) or re.fullmatch(rf"{_STREET}|{_AREA}", words[1], re.IGNORECASE)
    ):
        return []
    return [name]


def _is_somebodys_name(text: str, word: str) -> bool:
    """"Dunphy" is Robert Dunphy, and not his Dunphy Properties, unless the text says so."""
    return any(
        before[1].lower() in FIRST_NAMES or _TITLE_BEFORE.search(f"{before[1]} ")
        for before in re.finditer(rf"\b([A-Z][\w'’.-]*) (?i:{re.escape(word)})\b(?! (?:{_ORGANIZATION_WORDS})\b| (?:&|and) )", text)
    )


# "Herman Miller's online store": a company with somebody's name
_OF_A_COMPANY = re.compile(r"['’]s? (?:online (?:store|shop)|website|web site|customer (?:line|service|support)|corporate)\b")


def not_people(text: str, names: list[str]) -> set[str]:
    """The ``names`` that the text uses only for organizations and places, or for a part of them."""
    things = find_named(get_nlp()(text)) if names else []
    result = set()
    for name in names:
        uses = [m.span() for m in re.finditer(rf"\b{re.escape(name)}\b", text)]
        if uses and all(
            any(t.start <= start and end <= t.end for t in things) or _OF_A_COMPANY.match(text, end) for start, end in uses
        ):
            result.add(name)
    return result


def _add_known_again(text: str, found: list[Thing], add: Callable[..., None], *, people_known: bool = True) -> None:
    """"Brightwell" after "Brightwell Logistics", "the Mustang" after "a red Ford Mustang"."""
    for thing in list(found):
        words = thing.key.split()
        if thing.kind == VEHICLE:
            short = [w for w in words if len(w) > 2 and w not in _BODY.split("|")]
        elif thing.kind == ORGANIZATION and thing.type != "branch":
            short = [w for w in words[:1] if not is_english(w) and w not in FIRST_NAMES | SURNAMES and not is_place_name(w) and not re.fullmatch(MAKE, w, re.IGNORECASE)]
            short = short or _without_last_word(thing)
        elif thing.kind == PLACE and thing.type == "city or region":
            if not people_known and thing.key in FIRST_NAMES | SURNAMES:
                continue  # "Charlotte pushed me", after "Charlotte, NC"
            short = [thing.key, thing.key.removesuffix(" city")]
        else:
            continue
        if thing.kind == ORGANIZATION:
            short = [w for w in short if not _is_somebodys_name(text, w)]
        for word in short:
            article = r"(?:[Tt]he )?" if thing.kind == VEHICLE else ""
            for match in re.finditer(rf"\b{article}(?i:{re.escape(word)})\b(?!['’]?[a-z])", text):
                if thing.kind == PLACE and is_english(word) and starts_sentence(text, match.start()) and not verb_after(text, match.end()):
                    continue
                before = re.search(r"([A-Z][\w'’-]+) $", text[: match.start()])
                if thing.kind == ORGANIZATION and before and before[1].lower() in FIRST_NAMES:
                    continue  # "Sal Moretti" is no part of "Moretti & Sons"
                if any(c.isupper() for c in match.group().removeprefix("The ")):
                    add(*match.span(), thing.kind, thing.type, thing.key, thing.noun, thing.tail)


# =============================================================================
# Stand-ins and labels
# =============================================================================

@dataclass
class Labels:
    """How to find the stand-ins in any text of the result."""

    words: dict[str, str]            # Stand-in word -> label
    tails: dict[str, set[str]]       # Stand-in word -> what was put after it, such as "Street". Descriptions have none
    dates: dict[str, str]            # What a date or time says -> label
    parts: dict[str, str] = field(default_factory=dict)  # Month and year of the stand-ins: a date can come in pieces

    @cached_property
    def _pattern(self) -> re.Pattern[str]:
        """All stand-ins in one search. The longest come first: "Denver" is also the start of "Denverton"."""
        def longest_first(words: Iterable[str]) -> list[str]:
            return [re.escape(w) for w in sorted(words, key=lambda w: (-len(w), w))]

        names = "|".join(
            word + (rf"(?:(?:{'|'.join(tails)})(?!\w))?" if (tails := longest_first(self.tails[word])) else "")
            for word in longest_first(self.tails)
        )
        looks = "|".join(longest_first(w for w in self.words if w not in self.tails))
        return re.compile(
            rf"\b(?:(?:an?|the)\s+)?(?P<name>{names or '(?!)'})"
            rf"|(?:\ba (?=(?:{looks or '(?!)'}) look))?\b(?P<look>{looks or '(?!)'})(?: look)?\b", re.IGNORECASE
        )

    @cached_property
    def _word(self) -> re.Pattern[str]:
        return re.compile("|".join(re.escape(w) for w in sorted(self.words, key=len, reverse=True)))

    def changes(self, text: str) -> Iterator[tuple[int, int, str]]:
        lower = text.lower()
        if any(word in lower for word in self.words):
            for match in self._pattern.finditer(text):
                word = self._word.match((match["name"] or match["look"]).lower())
                assert word is not None  # noqa: S101 - it is one of them
                yield *match.span(), self.words[word.group()]
        if not self.dates:
            return
        for match in _DATE.finditer(text):
            if label := self.dates.get(str(_read_date(match))):
                yield *match.span(), label
        for match in re.finditer(r"\b(?:19|20)\d\d\b", text):
            if label := self.dates.get(str((int(match.group()), 0, 0))) or self.parts.get(match.group()):
                yield *match.span(), label
        for match in _MONTH_ALONE.finditer(text):
            if label := self.dates.get(str((0, _month(match.group()), 0))) or self.parts.get(match.group()):
                yield *match.span(), label
        for match in _WEEKDAY.finditer(text):
            if label := self.dates.get(match.group().lower()):
                yield *match.span(), label
        for match in _TIME.finditer(text):
            if label := self.dates.get(str(_read_time(match))):
                yield *match.span(), label
        for match in _ISO_TIME.finditer(text):
            if label := self.dates.get(str(int(match[1]) * 60 + int(match[2]))):
                yield *match.span(), label


def assign(things: list[Thing], text: str, narrative: str, replaced: set[str]) -> Labels:
    """Give every thing its label and its stand-in. Only what is ``replaced`` will be looked for."""
    pools = {
        "name": _unused(_ORGANIZATION_NAMES, narrative), "street": _unused(_STREET_NAMES, narrative),
        "city": _unused(_CITY_NAMES, narrative), VEHICLE: _unused(_VEHICLE_NAMES, narrative),
        DESCRIPTION: _unused(_DESCRIPTION_WORDS, narrative),
    }
    labels: dict[tuple[str, str], str] = {}
    words: dict[tuple[str, str], str] = {}
    seen: Counter[str] = Counter()
    # A woman called April stays April, so no date may move to that month
    staying = {
        _month(m.group()) for m in _MONTH_ALONE.finditer(text) if not any(t.start <= m.start() < t.end for t in things)
    }
    moved = _move_dates(things, staying)
    # "March 3" is the same day as "March 3, 2025", if the text has no other March 3
    whole = [t.key for t in things if t.type == "date" and not t.key.startswith("(0,")]
    same_day = {f"(0,{k.split(',', 1)[1]}": k for k in whole if len({o for o in whole if o.split(",", 1)[1] == k.split(",", 1)[1]}) == 1}
    result = Labels({}, {}, {})
    for thing in things:
        same = (thing.kind + thing.noun, same_day.get(thing.key, thing.key))
        close = "]" if thing.noun.startswith("[") else ""
        while same not in labels or (seen[thing.noun] and labels[same] in narrative):
            seen[thing.noun] += 1
            labels[same] = f"{thing.noun} {seen[thing.noun]}{close}"
        thing.label = labels[same]
        if thing.kind == DATE:
            thing.stand_in, key = moved[thing.key]
            if thing.kind not in replaced:
                continue
            result.dates[key] = thing.label
            if thing.type == "date":
                for part in re.findall(r"[A-Z][a-z]+|\d{4}", thing.stand_in):
                    result.parts.setdefault(part, thing.label)
            continue
        if same not in words:
            pool = thing.kind if thing.kind in pools else "city" if thing.type == "city or region" else "street" if thing.tail == "Street" else "name"
            words[same] = next(pools[pool])
        word = words[same]
        if thing.kind not in replaced:
            continue
        result.words[word.lower()] = thing.label
        said = text[thing.start : thing.end]
        article = re.match(r"(?:an?|the)[ ]", said, re.IGNORECASE)
        if thing.kind == DESCRIPTION:
            after = re.search(r"\b(?:with|wearing) $", text[: thing.start])
            thing.stand_in = f"a {word} look" if after else word
            continue
        tail = f" {thing.tail}" if thing.tail else ""
        thing.stand_in = f"{article.group() if article else ''}{word}{tail}"
        result.tails.setdefault(word.lower(), set()).update({tail} - {""})
    return result


def _unused(names: list[str], narrative: str) -> Iterator[str]:
    lower = narrative.lower()
    for length in count():
        for ending in product(("ton", "field", "worth", "ham", "ley"), repeat=length):
            yield from (n for name in names if (n := name + "".join(ending)).lower() not in lower)


# =============================================================================
# Dates and times
# =============================================================================

def _month(name: str) -> int:
    return next(i for i, month in enumerate(_MONTHS, 1) if month.startswith(name.lower()[:3]))


def _read_date(match: re.Match[str]) -> tuple[int, int, int] | None:
    """Year, month and day; 0 if not said."""
    if match["iso"]:
        year, month, day = (int(n) for n in match["iso"].split("-"))
    elif match["numeric"]:
        month, day, year = (int(n) for n in re.split(r"[/-]", match["numeric"]))
        if month > 12:
            month, day = day, month
        year += 0 if year > 99 else 2000 if year < 50 else 1900
    elif match["m3"]:
        return int(match["y3"]), _month(match["m3"]), 0
    else:
        month, day = _month(match["m1"] or match["m2"]), int(match["d1"] or match["d2"])
        year = int(match["y1"] or match["y2"] or 0)
    try:
        date(year or 2024, month, day)
    except ValueError:
        return None
    return year, month, day


def _read_time(match: re.Match[str]) -> int | str | None:
    """Minutes since midnight, or "9:15" if nobody says which half of the day."""
    if match["military"]:
        hour, minute, half = int(match["military"][:2]), int(match["military"][2:]), "24"
    else:
        hour, minute = int(match["h"] or match["h2"]), int(match["m"] or 0)
        half = (match["half"] or match["half2"] or "").lower().replace(".", "")
    if hour > 23 or minute > 59 or (half in {"am", "pm"} and not 1 <= hour <= 12):
        return None
    if half == "am":
        hour %= 12
    elif half == "pm":
        hour = hour % 12 + 12
    elif not half and hour < 13:
        return f"{hour}:{minute:02d}"
    return hour * 60 + minute


def _move_dates(things: list[Thing], staying: set[int]) -> dict[str, tuple[str, str]]:
    """What stands in for each date and time, and how to recognize that again."""
    result: dict[str, tuple[str, str]] = {}
    days = {t.key: tuple(int(n) for n in re.findall(r"\d+", t.key)) for t in things if t.type == "date"}

    def shifted(when: tuple[int, ...], weeks: int) -> date:
        year, month, day = when
        # After 28 years the calendar repeats
        return date((year or 2024) + (28 if year else 0), month or 7, day or 15) + timedelta(weeks=weeks, days=_DAYS_LATER)

    def fits(weeks: int) -> bool:
        # "May" is also a verb, so nothing could tell a stand-in "May" from it
        if any(shifted(d, weeks).month == 5 for d in days.values() if not d[0] and not d[2]):
            return False
        if any(shifted(d, weeks).month in staying for d in days.values()):
            return False
        return all(shifted(d, weeks).year == (d[0] or 2024) + (28 if d[0] else 0) for d in days.values())

    tries = (5, -5, 9, -9, 14, -14, 3, -3, 2, -2, 1, -1, 4, -4, 7, -7, 11, -11, 18, -18, 22, -22)
    weeks = next((w for w in tries if fits(w)), 26)
    for key, (year, month, day) in days.items():
        new = shifted((year, month, day), weeks)
        name = _MONTHS[new.month - 1].capitalize()
        if not year and not day:
            result[key] = name, str((0, new.month, 0))
        elif not month:
            result[key] = str(new.year), str((new.year, 0, 0))
        elif not day:
            result[key] = f"{name} {new.year}", str((new.year, new.month, 0))
        elif year:
            result[key] = f"{name} {new.day}, {new.year}", str((new.year, new.month, new.day))
        else:
            result[key] = f"{name} {new.day}", str((0, new.month, new.day))

    for number, weekday in enumerate(_DAYS):
        later = _DAYS[(number + _DAYS_LATER) % 7]
        result[weekday.lower()] = later, later.lower()

    times = {t.key for t in things if t.type == "time"}
    # In the same order as the real ones, and in the same half of the day
    for start in (0, 720):
        inside = sorted(int(k) for k in times if k.isdigit() and start <= int(k) < start + 720)
        for minutes, free in zip(inside, _spread(inside, start), strict=True):
            hour = free // 60 % 12 or 12
            result[str(minutes)] = f"{hour}:{free % 60:02d} {'PM' if start else 'AM'}", str(free)
    unclear = sorted((k for k in times if ":" in k), key=lambda k: tuple(int(n) for n in k.split(":")))
    at = [int(k.split(":")[0]) * 60 + int(k.split(":")[1]) for k in unclear]
    for key, free in zip(unclear, _spread(at, 60), strict=True):
        text = f"{free // 60}:{free % 60:02d}"
        result[key] = text, text
    return result


def _spread(taken: list[int], start: int) -> list[int]:
    """As many free minutes, evenly over half a day."""
    step = 700 // (len(taken) + 1)
    free: list[int] = []
    for number in range(1, len(taken) + 1):
        minute = start + number * step
        while minute in taken or minute in free:
            minute += 1
        free.append(minute)
    return free
