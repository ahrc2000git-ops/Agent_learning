# SYT-03 · Database — record schema with versioned attribution

**Segment:** DB · **Size:** medium · **Depends on:** nothing · **Unlocks:** real persistence for SYT-01

## Goal
The persistent schema for Syteview's record, honouring the PRD's non-negotiables: append-only events, immutable extraction, versioned attribution, and client-scoped rows from day one.

## In scope
- Relational schema + migrations for: `clients`, `projects`, `users`, `walks`, `observations` (immutable extraction: walk, timestamp, frame, pose, state, confidence, evidence), `attributions` (versioned: place, drawing/georeference/placement versions, confidence, superseded-by), `places` (graph relations: contains/adjoins/entered-from/instance-of, valid-from/to), `reports` + `report_versions` (immutable once published), `issues` (open until marked complete, with history events), `events` (append-only log).
- Every client-owned table carries `client_id`; foreign keys and indexes included.
- A repository/data-access layer the API can use instead of the in-memory store.
- Seed script with two demo clients and one project each, for isolation testing.

## Out of scope
- Row-level security policies/leakage suite (follow-up ticket), backups/deletion certificate, vector storage (SYT-04), media blob storage layout.

## Acceptance criteria
1. Migrations run cleanly from empty and are idempotent.
2. An observation's extraction fields cannot be updated at the ORM/model layer; attribution changes insert a new version, never an update.
3. Every client-owned table has `client_id` — a schema test asserts this mechanically.
4. Publishing a report freezes its version; a correction creates a successor version linked to the original.
5. Repository integration tests cover: create project, record walk + observations, attribute, publish report, correct attribution, verify successor version.
6. `README.md` documents the schema diagram (tables + relations) and how to run migrations/seed.

## PRD reference
§04 (REC-1, REC-5, REC-9..11), SET-28 (place graph), RPT-8/RPT-13, ISO-2 (client on every row).
