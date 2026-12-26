"""
Pass 54 — Witnesses

Marks the people who, according to the narrator, saw, heard or filmed what
happened. Somebody without a name ("a customer") is added, because a reader may
want to find them.
"""

import re

from ntnrt.core.context import TransformContext
from ntnrt.core.ids import new_id
from ntnrt.ir.enums import EntityRole, EntityType, Participation
from ntnrt.ir.schema_v0_1 import Entity
from ntnrt.nlp import witnesses
from ntnrt.nlp.spacy_loader import get_nlp

_ARTICLE = re.compile(r"^(?:the|an?|one) ")

PASS_NAME = "p54_find_witnesses"


def find_witnesses(ctx: TransformContext) -> TransformContext:
    """Set ``is_witness`` on the people in ``ctx.entities``, and add the ones not listed yet."""
    people = [e for e in ctx.entities if e.label and e.role != EntityRole.REPORTER]
    for entity in people:
        entity.is_witness = entity.role == EntityRole.WITNESS
    text = ctx.normalized_text or ctx.raw_text
    for label, places in witnesses.find_witnesses(get_nlp()(text), [e.label for e in people if e.label]).items():
        found = _find(label, people)
        if found is None:
            found = Entity(
                id=new_id("ent"), type=EntityType.PERSON, label=label,
                role=EntityRole.WITNESS, participation=Participation.INCIDENT,
            )
            ctx.entities.append(found)
            people.append(found)
        elif (
            label[0].isupper()
            and not found.relation
            and found.label
            and len(label.split()) > len(found.label.split())
        ):
            found.label = label  # "Priya Nair" was listed as "Nair"
        found.is_witness = True
        found.named_in += [
            s.id for s in ctx.segments if s.id not in found.named_in and any(s.start_char <= p < s.end_char for p in places)
        ]
    count = sum(e.is_witness for e in ctx.entities)
    if count:
        ctx.add_trace(pass_name=PASS_NAME, action="find_witnesses", after=f"{count} witnesses")
    return ctx


def _find(label: str, people: list[Entity]) -> Entity | None:
    """The listed person: by name, by part of it, or as the only "Reporter's neighbor"."""
    words = set(re.findall(r"[\w'’-]+", label.lower()))
    same = [e for e in people if e.label and (
        _ARTICLE.sub("", e.label.lower()) == _ARTICLE.sub("", label.lower())
        or label[0].isupper() and e.label[0].isupper() and set(re.findall(r"[\w'’-]+", e.label.lower())) <= words
        or e.relation and label == f"Reporter's {e.relation}"
    )]
    return same[0] if len(same) == 1 else None
