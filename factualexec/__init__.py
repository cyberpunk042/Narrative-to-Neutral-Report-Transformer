"""FactualReport Platform — the queue and the job store beneath it.

SDD-001 (docs/future/FactualReportPlatform_SDD.md). This package is the
platform's primitives: nothing here runs a report, nothing here serves a UI.
B1 lands the store, the queue, and the configuration; B2 lands workers.

The store is the source of truth. Redis holds the queue so workers can pull
fast and crash-reclaim; losing Redis never loses a job or an event.
"""
