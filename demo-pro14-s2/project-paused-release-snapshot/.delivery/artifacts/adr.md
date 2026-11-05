---
artifact: adr
stage: architecture
role: architect
gate: decision-record
---

# ADR-0001 — Add a queue consumer and search index

- **Status:** accepted
- **Date:** 2026-11-05
- **Decides:** How invoice lookups are served under burst load.

## Context

Support cannot locate invoices quickly against the shared spreadsheet.

## Decision

Add an async queue consumer and a search index fed from it.

## Consequences

Lookups are fast; eventual consistency is introduced between write and searchability.

## Alternatives rejected

- **Scale the database** — attractive because no new moving parts. Rejected because cost at this volume, and still synchronous
