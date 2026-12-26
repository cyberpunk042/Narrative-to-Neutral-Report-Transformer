"""Sentences for the OBSERVED EVENTS section. See ntnrt/nlp/observed_events.py."""

import re
from bisect import bisect_right
from itertools import accumulate
from typing import Any

from ntnrt.nlp.accusing_words import without_person_labels
from ntnrt.nlp.observed_events import observed_events
from ntnrt.render.neutral import hedged_words

# =============================================================================
# Verb Conjugation
# =============================================================================

# Past tense mappings for irregular verbs
IRREGULAR_PAST_TENSE = {
    'grab': 'grabbed',
    'deal': 'dealt',
    'run': 'ran',
    'run over': 'ran over',
    'come': 'came',
    'come over': 'came over',
    'put': 'put',
    'get': 'got',
    'get out': 'got out',
    'say': 'said',
    'go': 'went',
    'see': 'saw',
    'hear': 'heard',
    'take': 'took',
    'give': 'gave',
    'find': 'found',
    'tell': 'told',
    'make': 'made',
    'think': 'thought',
    'know': 'knew',
    'feel': 'felt',
    'become': 'became',
    'begin': 'began',
    'break': 'broke',
    'bend': 'bent',
    'bind': 'bound',
    'bite': 'bit',
    'blow': 'blew',
    'build': 'built',
    'dig': 'dug',
    'feed': 'fed',
    'flee': 'fled',
    'hang': 'hung',
    'kneel': 'knelt',
    'quit': 'quit',
    'seek': 'sought',
    'sell': 'sold',
    'slide': 'slid',
    'spin': 'spun',
    'spit': 'spat',
    'split': 'split',
    'spread': 'spread',
    'sting': 'stung',
    'sweep': 'swept',
    'bring': 'brought',
    'buy': 'bought',
    'catch': 'caught',
    'choose': 'chose',
    'do': 'did',
    'draw': 'drew',
    'drive': 'drove',
    'eat': 'ate',
    'fall': 'fell',
    'fight': 'fought',
    'fly': 'flew',
    'forget': 'forgot',
    'freeze': 'froze',
    'grow': 'grew',
    'have': 'had',
    'hide': 'hid',
    'hit': 'hit',
    'hold': 'held',
    'hurt': 'hurt',
    'keep': 'kept',
    'lay': 'laid',
    'lead': 'led',
    'leave': 'left',
    'lend': 'lent',
    'let': 'let',
    'lie': 'lay',
    'lose': 'lost',
    'mean': 'meant',
    'meet': 'met',
    'pay': 'paid',
    'read': 'read',
    'ride': 'rode',
    'ring': 'rang',
    'rise': 'rose',
    'send': 'sent',
    'set': 'set',
    'shake': 'shook',
    'shine': 'shone',
    'shoot': 'shot',
    'show': 'showed',
    'shut': 'shut',
    'sing': 'sang',
    'sit': 'sat',
    'sleep': 'slept',
    'speak': 'spoke',
    'spend': 'spent',
    'stand': 'stood',
    'steal': 'stole',
    'stick': 'stuck',
    'strike': 'struck',
    'swim': 'swam',
    'swing': 'swung',
    'teach': 'taught',
    'tear': 'tore',
    'throw': 'threw',
    'understand': 'understood',
    'wake': 'woke',
    'wear': 'wore',
    'win': 'won',
    'write': 'wrote',
    # Phrasal verbs
    'jump out': 'jumped out',
    'step back': 'stepped back',
    'walk out': 'walked out',
    'pull over': 'pulled over',
    'come out': 'came out',
    'find out': 'found out',
    'go out': 'went out',
    'look at': 'looked at',
    'look for': 'looked for',
    # Common verbs that end in consonant
    'whisper': 'whispered',
    'threaten': 'threatened',
    'happen': 'happened',
    'open': 'opened',
    'listen': 'listened',
    'offer': 'offered',
    'answer': 'answered',
    'enter': 'entered',
    'order': 'ordered',
    'suffer': 'suffered',
    'wonder': 'wondered',
    'consider': 'considered',
    'discover': 'discovered',
    'remember': 'remembered',
    'cover': 'covered',
    'recover': 'recovered',
    # Common speech/action verbs
    'call': 'called',
    'pull': 'pulled',
    'push': 'pushed',
    'yell': 'yelled',
    'scream': 'screamed',
    'search': 'searched',
    'approach': 'approached',
    'arrive': 'arrived',
    'document': 'documented',
    'diagnose': 'diagnosed',
    'file': 'filed',
    'receive': 'received',
    'ask': 'asked',
    'start': 'started',
    'work': 'worked',
    'walk': 'walked',
    'laugh': 'laughed',
    'jump': 'jumped',
    'research': 'researched',
    'complain': 'complained',
    'charge': 'charged',
}


def conjugate_past_tense(verb: str) -> str:
    """
    Convert verb to past tense.

    Examples:
        grab -> grabbed
        run over -> ran over
        search -> searched
    """
    if not verb:
        return verb

    verb_lower = verb.lower().strip()

    # Check irregular verbs first
    if verb_lower in IRREGULAR_PAST_TENSE:
        return IRREGULAR_PAST_TENSE[verb_lower]

    # Regular verb conjugation
    if verb_lower.endswith('e'):
        return verb_lower + 'd'
    elif verb_lower.endswith('y') and len(verb_lower) > 1 and verb_lower[-2] not in 'aeiou':
        return verb_lower[:-1] + 'ied'
    elif verb_lower.endswith('er') or verb_lower.endswith('en'):
        # Verbs ending in -er or -en: whisper->whispered, threaten->threatened
        return verb_lower + 'ed'
    elif len(verb_lower) > 2 and verb_lower[-1] not in 'aeiouwy' and verb_lower[-2] in 'aeiou' and verb_lower[-3] not in 'aeiou':
        # Double consonant only for CVC pattern (stop->stopped)
        # But not for words like 'search' where last vowel isn't stressed
        if verb_lower[-1] in 'bdfgklmnprst' and len(verb_lower) <= 5:
            return verb_lower + verb_lower[-1] + 'ed'
        return verb_lower + 'ed'
    else:
        return verb_lower + 'ed'


def get_strict_event_sentences(
    segments: list[Any],
    entities: list[Any] | None = None,
    unclear: list[str] | None = None,
    told: list[Any] | None = None,
    sources: dict[str, str] | None = None,
    origins: dict[str, list[str]] | None = None,
) -> list[str]:
    """
    The sentences of the OBSERVED EVENTS section, in the order they were told.

    Args:
        unclear: Receives the events whose actor or object the narrative leaves open
        told: Receives the verb of every listed event, for `is_told`
        sources: Receives the narrator's sentence behind every line, verbatim
        origins: Receives the IDs of the segments that tell every line
    """
    if not segments:
        return []

    with_text = [s for s in segments if getattr(s, 'text', None)]
    full_text = ' '.join(s.text for s in with_text)
    names = [e.label for e in entities or [] if getattr(e, 'label', None)]
    said: dict[str, str] = {}
    places: dict[str, list[int]] = {}
    combined = observed_events(full_text, names, conjugate_past_tense, unclear, told, hedged_words(segments), said, places)

    # These sentences are built from the original text, so the policy rule that turns
    # "cop" into "officer" in the narrative has not seen them. Nor have those for labels.
    if unclear is not None:
        unclear[:] = [_neutral_labels(s) for s in unclear]
    if sources is not None:
        for line, sentence in said.items():
            sources.setdefault(_neutral_labels(line), sentence)
    if origins is not None:
        ends = list(accumulate(len(s.text) + 1 for s in with_text))
        for line, positions in places.items():
            origins.setdefault(_neutral_labels(line), []).extend(with_text[bisect_right(ends, p)].id for p in positions)
    return [_neutral_labels(s) for s in combined]


def _neutral_labels(sentence: str) -> str:
    sentence = re.sub(r'\bcop(?=\s+(?:cars?|cruisers?|vehicles?|vans?|station)\b)', 'police', sentence, flags=re.IGNORECASE)
    return without_person_labels(re.sub(r'\bcop(s?)\b', r'officer\1', sentence, flags=re.IGNORECASE))
