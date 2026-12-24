# NTNRT Architecture Guide

> **Version**: v0.3.1 (Post-Remediation)  
> **Last Updated**: 2026-01-14  
> **Status**: Living Document

This document provides visual explanations of NTNRT's core architectural patterns.

---

## Table of Contents

1. [High-Level Pipeline Flow](#1-high-level-pipeline-flow)
2. [NLP Interface Pattern](#2-nlp-interface-pattern)
3. [Pass Architecture](#3-pass-architecture)
4. [IR Data Flow](#4-ir-data-flow)
5. [Entity Resolution Flow](#5-entity-resolution-flow)
6. [Policy Engine Design](#6-policy-engine-design)
7. [Rendering Pipeline](#7-rendering-pipeline)

---

## 1. High-Level Pipeline Flow

The NTNRT pipeline transforms narrative text through a series of passes, building up a rich Intermediate Representation (IR).

```
                              NTNRT PIPELINE
    ════════════════════════════════════════════════════════════════

    INPUT                      PASSES                         OUTPUT
    ─────                      ──────                         ──────

                    ┌─────────────────────────────┐
    "I saw the      │                             │
     officer grab   │  p00 → p10 → p20 → p22 →   │      Structured
     my arm..."  ──►│  p25 → p30 → p32 → p34 →   │──►   JSON + 
                    │  p40 → p50 → p60 → p70 →   │      Neutral
                    │  p80                        │      Text
                    │                             │
                    └─────────────────────────────┘
                               ▲
                               │
                    ┌──────────┴──────────┐
                    │   TransformContext   │
                    │   (Accumulating IR)  │
                    └─────────────────────┘
```

### Pass Overview

| Pass | Name | Responsibility |
|------|------|----------------|
| p00 | Normalize | Unicode normalization, whitespace cleanup |
| p10 | Segment | Split into sentences/segments |
| p20 | Tag Spans | Identify semantic spans (quantities, times, etc.) |
| p22 | Classify | Statement type (observation/claim/quote) |
| p25 | Annotate | Add context annotations |
| p30 | Identifiers | Extract names, badges, IDs |
| p32 | Entities | Extract and resolve entities |
| p34 | Events | Extract events and link to entities |
| p40 | Build IR | Assemble complete IR structure |
| p50 | Policy | Apply neutralization rules |
| p60 | Augment | Add metadata |
| p70 | Render | Generate neutral text |
| p80 | Package | Create final output |

---

## 2. NLP Interface Pattern

The NLP layer uses **interfaces** to decouple passes from specific NLP implementations. This enables pluggable backends.

```
                    ┌─────────────────────────────────────┐
                    │           NTNRT Pipeline             │
                    │                                     │
   ┌────────────────┴─────────────────┐                   │
   │                                  │                   │
   ▼                                  ▼                   ▼
┌─────┐                           ┌─────┐            ┌─────────┐
│ p32 │ ──uses──► EntityExtractor │ p34 │ ──uses──► EventExtractor
└─────┘              ▲            └─────┘              ▲
                     │                                 │
         ┌───────────┴────────────┐         ┌──────────┴────────────┐
         │                        │         │                       │
    SpacyEntity            StubEntity   SpacyEvent             StubEvent
    Extractor              Extractor    Extractor              Extractor
         │                                  │
         ▼                                  ▼
      [spaCy]                            [spaCy]
         
    Future: HuggingFaceExtractor, NativeJarExtractor, JSONInstructExtractor
```

### Interface Definitions

```
┌─────────────────────────────────────────────────────────────────────┐
│                     ntnrt/nlp/interfaces.py                          │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐     │
│  │   SpanTagger    │  │ EntityExtractor │  │ EventExtractor  │     │
│  │   (Abstract)    │  │   (Abstract)    │  │   (Abstract)    │     │
│  ├─────────────────┤  ├─────────────────┤  ├─────────────────┤     │
│  │ + name: str     │  │ + name: str     │  │ + name: str     │     │
│  │ + tag(text)     │  │ + extract(text) │  │ + extract(text) │     │
│  │   → [SpanTag    │  │   → [EntityEx   │  │   → [EventEx    │     │
│  │      Result]    │  │      tractResult]│  │      tractResult]│    │
│  └─────────────────┘  └─────────────────┘  └─────────────────┘     │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

### Backend Swapping (for Testing)

```
    Production Mode                    Test Mode
    ───────────────                    ─────────
    
    ┌─────────────┐                    ┌─────────────┐
    │    p32      │                    │    p32      │
    └──────┬──────┘                    └──────┬──────┘
           │                                  │
           │ get_extractor()                  │ set_extractor(stub)
           ▼                                  ▼
    ┌─────────────────┐               ┌─────────────────┐
    │ SpacyEntity     │               │ StubEntity      │
    │ Extractor       │               │ Extractor       │
    │                 │               │                 │
    │ (real NLP)      │               │ (returns [])    │
    └─────────────────┘               └─────────────────┘
    
    → Full extraction                  → Fast, deterministic tests
```

---

## 3. Pass Architecture

Each pass follows a consistent pattern: receive context, process, return context.

```
                         PASS ANATOMY
    ═══════════════════════════════════════════════════════

    ┌─────────────────────────────────────────────────────┐
    │                   TransformContext                   │
    │  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌────────┐  │
    │  │ segments │ │  spans   │ │ entities │ │ events │  │
    │  └──────────┘ └──────────┘ └──────────┘ └────────┘  │
    │  ┌──────────┐ ┌──────────┐ ┌──────────┐            │
    │  │ identif. │ │uncertainty│ │  trace   │            │
    │  └──────────┘ └──────────┘ └──────────┘            │
    └────────────────────┬────────────────────────────────┘
                         │
                         │ input
                         ▼
              ┌─────────────────────┐
              │       PASS          │
              │                     │
              │  1. Read from ctx   │
              │  2. Process data    │
              │  3. Add to ctx      │
              │  4. Add trace       │
              │                     │
              └──────────┬──────────┘
                         │
                         │ output (same ctx, mutated)
                         ▼
    ┌─────────────────────────────────────────────────────┐
    │                   TransformContext                   │
    │           (now with more data populated)            │
    └─────────────────────────────────────────────────────┘
```

### Pass Contract

```python
# Every pass follows this signature:
def pass_name(ctx: TransformContext) -> TransformContext:
    """
    1. Read: Access what we need from ctx
    2. Process: Do our work (using interfaces if NLP needed)
    3. Write: Add results to ctx
    4. Trace: Log what we did
    5. Return: Same ctx object
    """
    pass
```

---

## 4. IR Data Flow

The Intermediate Representation builds up through the passes:

```
    p00        p10          p20           p22          p25
    ───        ───          ───           ───          ───
    
    raw_text → [Segment] → [Semantic  → [Statement → [Context
                            Span]        Type]        Annotations]
    
    
    p30           p32          p34          p40
    ───           ───          ───          ───
    
    [Identifier] → [Entity] → [Event] → [Complete IR]
                      │           │          │
                      │           │          ▼
                      │           │     ┌──────────┐
                      │           └────►│ Entity   │◄── Actor
                      │                 │ Graph    │
                      └────────────────►│          │◄── Target
                                        └──────────┘
    
    
    p50          p60          p70           p80
    ───          ───          ───           ───
    
    [Policy   → [Metadata] → [Rendered  → [TransformResult]
     Decision]               Text]
```

### IR Schema Relationships

```
    ┌───────────────────────────────────────────────────────────────┐
    │                       TransformResult                          │
    ├───────────────────────────────────────────────────────────────┤
    │                                                               │
    │  ┌─────────┐    contains    ┌──────────────┐                  │
    │  │ Segment │───────────────►│ SemanticSpan │                  │
    │  │         │                │              │                  │
    │  │ id      │                │ segment_id   │◄─────────┐       │
    │  │ text    │                │ start_char   │          │       │
    │  │ type    │                │ end_char     │          │       │
    │  └─────────┘                └──────────────┘          │       │
    │       │                            ▲                  │       │
    │       │                            │                  │       │
    │       │                     ┌──────┴───────┐          │       │
    │       │                     │              │          │       │
    │       ▼               ┌─────┴────┐   ┌─────┴────┐     │       │
    │  ┌─────────┐          │  Entity  │   │  Event   │     │       │
    │  │ Identif.│◄────────►│          │   │          │     │       │
    │  │         │          │ mentions │───┤ actor_id │─────┘       │
    │  │ type    │          │ (span    │   │ target_id│             │
    │  │ value   │          │  IDs)    │   │ source   │             │
    │  └─────────┘          └──────────┘   │ _spans   │             │
    │                                      └──────────┘             │
    │                                                               │
    │  ┌──────────────────┐    ┌──────────────────┐                 │
    │  │ UncertaintyMarker│    │  PolicyDecision  │                 │
    │  │                  │    │                  │                 │
    │  │ type             │    │ rule_id          │                 │
    │  │ affected_ids     │    │ action           │                 │
    │  │ description      │    │ original         │                 │
    │  └──────────────────┘    │ replacement      │                 │
    │                          └──────────────────┘                 │
    └───────────────────────────────────────────────────────────────┘
```

---

## 5. Entity Resolution Flow

Entity extraction involves NLP detection, resolution, and linking:

```
    INPUT: "The driver hit the passenger. He fled."
    
    
    STEP 1: NLP Detection (Backend)
    ════════════════════════════════
    
        EntityExtractor.extract(text)
                │
                ▼
        ┌────────────────────────────────────────┐
        │ EntityExtractResult[]:                 │
        │                                        │
        │  [driver]  role=SUBJECT  conf=0.80     │
        │  [passenger] role=SUBJECT conf=0.80   │
        │  [He]      role=SUBJECT  conf=0.60    │
        │            (needs resolution)          │
        └────────────────────────────────────────┘
    
    
    STEP 2: Resolution (Pass)
    ═════════════════════════
    
        recent_entities = [driver, passenger]
        
        For "He" (conf < 0.7 = resolvable pronoun):
        
            candidates = [passenger, driver]  (reversed order)
            
            if len(candidates) > 1:
                → Create UncertaintyMarker (AMBIGUOUS_REFERENCE)
            
            match = candidates[0]  (most recent = passenger)
    
    
    STEP 3: Entity Graph
    ════════════════════
    
        ┌─────────────────────────────────────────┐
        │                ENTITIES                  │
        │                                         │
        │  ┌──────────────┐  ┌──────────────┐    │
        │  │ ent_001      │  │ ent_002      │    │
        │  │              │  │              │    │
        │  │ label:driver │  │ label:pass.  │    │
        │  │ role:SUBJECT │  │ role:SUBJECT │    │
        │  │ mentions:    │  │ mentions:    │    │
        │  │  [driver]    │  │  [passenger] │    │
        │  └──────────────┘  │  [He]        │    │
        │                    └──────────────┘    │
        │                                         │
        │  ┌────────────────────────────────────┐ │
        │  │ UNCERTAINTY                        │ │
        │  │                                    │ │
        │  │ "He" could refer to: driver,       │ │
        │  │ passenger                          │ │
        │  └────────────────────────────────────┘ │
        └─────────────────────────────────────────┘
```

---

## 6. Policy Engine Design

The policy engine applies neutralization rules based on the IR:

```
    ┌─────────────────────────────────────────────────────────────┐
    │                     POLICY ENGINE                            │
    └─────────────────────────────────────────────────────────────┘
    
    
    INPUT                     RULES                      OUTPUT
    ─────                     ─────                      ──────
    
    ┌──────────────┐      ┌──────────────┐      ┌──────────────┐
    │ TransformCtx │      │ default.yaml │      │ PolicyDecision│
    │              │      │              │      │               │
    │ - segments   │  +   │ - intent     │  =   │ rule_id       │
    │ - entities   │      │ - judgment   │      │ action        │
    │ - events     │      │ - emotion    │      │ original      │
    │ - spans      │      │ - inference  │      │ replacement   │
    └──────────────┘      └──────────────┘      └──────────────┘
    
    
    MATCHING FLOW:
    
        "He intentionally grabbed my arm"
                     │
                     ▼
        ┌─────────────────────────────┐
        │  Rule: intent_attribution   │
        │                             │
        │  keywords: [intentionally,  │
        │             deliberately]   │
        │                             │
        │  action: flag               │
        │  severity: high             │
        └──────────────────────────────┘
                     │
                     ▼
        ┌──────────────────────────────┐
        │  PolicyDecision              │
        │                              │
        │  rule_id: intent_attribution │
        │  action: flag                │
        │  original: "intentionally"   │
        │  replacement: null           │
        │  flag: INTENT_ATTRIBUTION    │
        └──────────────────────────────┘
```

### Rule Categories

```
    ┌────────────────────────────────────────────────────────────┐
    │                    NEUTRALIZATION RULES                     │
    ├────────────────────────────────────────────────────────────┤
    │                                                            │
    │  INTENT ATTRIBUTION          JUDGMENT WORDS                │
    │  ───────────────────         ──────────────                │
    │  "intentionally"             "suspicious"                  │
    │  "deliberately"              "aggressive"                  │
    │  "tried to"                  "threatening"                 │
    │  "wanted to"                 "uncooperative"               │
    │                                                            │
    │  → Flag or remove            → Flag or reframe             │
    │                                                            │
    │  EMOTION INFERENCE           CERTAINTY MARKERS             │
    │  ─────────────────           ─────────────────             │
    │  "angrily"                   "clearly"                     │
    │  "nervously"                 "obviously"                   │
    │  "aggressively"              "definitely"                  │
    │                                                            │
    │  → Flag or replace           → Flag or soften              │
    │                                                            │
    └────────────────────────────────────────────────────────────┘
```

---

## 7. Rendering Pipeline

The final rendering stage converts IR to neutral text:

```
                        RENDERING PIPELINE
    ═══════════════════════════════════════════════════════════
    
    ┌─────────────────────────────────────────────────────────┐
    │                    TransformContext                      │
    │                                                         │
    │  segments + entities + events + policy_decisions        │
    └────────────────────────┬────────────────────────────────┘
                             │
                             ▼
    ┌─────────────────────────────────────────────────────────┐
    │                    p70_render                            │
    │                                                         │
    │   ┌───────────────┐     ┌───────────────┐               │
    │   │ Template      │ OR  │ LLM Constrained│              │
    │   │ Renderer      │     │ Renderer       │              │
    │   │               │     │                │              │
    │   │ (rule-based)  │     │ (flan-t5-small)│              │
    │   └───────────────┘     └───────────────┘               │
    │           │                     │                        │
    │           │   VALIDATION GATE   │                        │
    │           │         │           │                        │
    │           ▼         ▼           ▼                        │
    │   ┌─────────────────────────────────────────────┐       │
    │   │  validate_llm_output()                       │       │
    │   │                                              │       │
    │   │  - No new facts                              │       │
    │   │  - No hallucination                          │       │
    │   │  - Words grounded in input                   │       │
    │   └─────────────────────────────────────────────┘       │
    │                         │                                │
    └─────────────────────────┼────────────────────────────────┘
                              │
                              ▼
                    ┌─────────────────┐
                    │  rendered_text  │
                    │                 │
                    │ "The individual │
                    │ made contact    │
                    │ with the arm."  │
                    └─────────────────┘
```

### LLM Guardrails

```
    ┌──────────────────────────────────────────────────────────────┐
    │                      LLM POLICY                               │
    ├──────────────────────────────────────────────────────────────┤
    │                                                              │
    │   ✓ LLMs ASSIST the transformation                           │
    │   ✗ LLMs do NOT DEFINE the transformation                    │
    │                                                              │
    │   ┌────────────────────────────────────────────────────┐    │
    │   │  ALLOWED                        NOT ALLOWED         │    │
    │   ├────────────────────────────────────────────────────┤    │
    │   │  • Rephrase existing facts      • Add new facts     │    │
    │   │  • Choose neutral synonyms      • Infer intent      │    │
    │   │  • Improve grammar              • Summarize events  │    │
    │   │  • Apply policy decisions       • Make judgments    │    │
    │   └────────────────────────────────────────────────────┘    │
    │                                                              │
    │   If LLM fails validation → fall back to template rendering  │
    │                                                              │
    └──────────────────────────────────────────────────────────────┘
```

---

## Architecture Principles

### 1. IR as the Domain

```
    ┌─────────────────────────────────────────────────────────────┐
    │  Everything flows through the Intermediate Representation   │
    │                                                             │
    │  INPUT → [IR building passes] → IR → [IR consuming passes] │
    │                                 ▲                           │
    │                                 │                           │
    │                          Single Source                      │
    │                          of Truth                           │
    └─────────────────────────────────────────────────────────────┘
```

### 2. Pass Isolation

```
    ┌──────────┐     ┌──────────┐     ┌──────────┐
    │  Pass A  │     │  Pass B  │     │  Pass C  │
    │          │     │          │     │          │
    │ No direct│     │ No direct│     │ No direct│
    │ coupling │     │ coupling │     │ coupling │
    └────┬─────┘     └────┬─────┘     └────┬─────┘
         │                │                │
         └────────────────┼────────────────┘
                          │
                          ▼
                 ┌─────────────────┐
                 │ TransformContext │
                 │  (shared state)  │
                 └─────────────────┘
```

### 3. Interface Abstraction

```
    GOAL: Passes don't know (or care) about NLP implementation
    
            ┌─────────────────────────────────────────┐
            │            In the Pass:                  │
            │                                         │
            │    extractor = get_extractor()          │
            │    results = extractor.extract(text)    │
            │                                         │
            │    # Could be spaCy, HuggingFace,       │
            │    # or native JAR - pass doesn't know! │
            └─────────────────────────────────────────┘
```

---

## File Structure Reference

```
ntnrt/
├── core/
│   ├── context.py          # TransformContext
│   ├── engine.py           # Pipeline orchestration
│   └── contracts.py        # Pass/Validator interfaces
│
├── ir/
│   ├── schema_v0_1.py      # IR data models
│   └── enums.py            # Type enumerations
│
├── nlp/
│   ├── interfaces.py       # SpanTagger, EntityExtractor, EventExtractor
│   ├── spacy_loader.py     # Centralized spaCy loading
│   └── backends/
│       ├── spacy_backend.py  # SpaCy implementations
│       └── stub.py           # Stub for testing
│
├── passes/
│   ├── p00_normalize.py    # Text normalization
│   ├── p10_segment.py      # Segmentation
│   ├── p20_tag_spans.py    # Span tagging
│   ├── p22_classify_statements.py
│   ├── p25_annotate_context.py
│   ├── p30_extract_identifiers.py
│   ├── p32_extract_entities.py  # Uses EntityExtractor
│   ├── p34_extract_events.py    # Uses EventExtractor
│   ├── p40_build_ir.py
│   ├── p50_policy.py
│   ├── p60_augment_ir.py
│   ├── p70_render.py
│   └── p80_package.py
│
├── policy/
│   ├── engine.py           # Policy matching
│   ├── loader.py           # YAML rule loading
│   └── rulesets/           # Default rules
│
└── output/
    └── structured.py       # JSON output building
```

---

## Remediation Status (2026-01)

| Issue | Status | Notes |
|-------|--------|-------|
| Shadow Pipeline | ✅ Fixed | p40 is now pure IR assembler |
| Duplicate spaCy Loading | ✅ Fixed | Centralized in `spacy_loader.py` |
| Mention-Span ID Contract | ✅ Fixed | Uses span IDs, not text |
| Interface Bypass | ✅ Fixed | p32/p34 use interfaces |
| Policy Disconnect | 🔴 Pending | Still matches on raw text |
| Hardcoded Models | 🔴 Pending | factualreport/ai/rephrase.py |

---

*This document should be updated as the architecture evolves.*
