---
artifact: adr
stage: architecture
role: architect
gate: decision-record
---

# ADR-0001 — Use a queue between intake and processing

- **Status:** accepted
- **Date:** 2026-11-02
- **Decides:** R1, R2

## Context

Invoice lookup requests arrive in bursts that overload synchronous processing, and the existing spreadsheet is not queryable at the volume support now handles.

## Decision

We will queue invoice lookup requests and process them asynchronously, with results written to a searchable index support queries directly.

## Consequences

Adds the operational complexity of a queue and a consumer process; lookups become eventually consistent rather than immediate, which the support team must be told to expect.

## Alternatives rejected

- **Synchronous lookup against a new index** — attractive because simpler to reason about and nothing to operate asynchronously. Rejected because cannot absorb the existing burst pattern without requests timing out, which is the condition discovery measured
