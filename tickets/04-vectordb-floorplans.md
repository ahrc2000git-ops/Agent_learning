# SYT-04 · VectorDB + floor-plan decomposition

**Segment:** VectorDB / drawing ingestion · **Size:** medium · **Depends on:** nothing (standalone pipeline + store) · **Unlocks:** walk mapper evidence (SYT-05)

## Goal
Ingest an issued vector PDF floor plan, decompose it into structured items and geometry, and index both for retrieval — the drawing side of the placement engine.

## In scope
- PDF vector extraction: lines, arcs, fills, and text with coordinates (no rasterising; scanned PDFs rejected cleanly per DWG-14).
- Item extraction with provenance: every text label, room tag, schedule row kept verbatim with sheet, position, source entity, and file hash (DWG-25); nothing discarded; unclassified items flagged.
- Geometric decomposition: wall candidate line-pairs, enclosed regions (rooms), openings; printed room areas used to validate derived polygons (DWG-17); mismatches marked `approximate`.
- A vector store: embeddings of text items + metadata (client, project, drawing version, sheet), queryable by text/similarity with hard metadata filters per client+project.
- A query API/module: `items_for_sheet(sheet)`, `search(project_id, text)`, `geometry_for_room(room_key)`.

## Out of scope
- Vision-model meaning reads (DWG-19, follow-up), CAD/DWG ingest, schedules completeness reports (deferred with Ask), raster/scanned content, cross-client anything.

## Acceptance criteria
1. A sample vector PDF floor plan ingests end to end; every text item is stored verbatim with provenance (file hash, sheet, position).
2. Zero manifest items dropped: a test compares extracted items against an independently written manifest of the sample sheet (DWG-25 gate).
3. Derived room polygons are validated against printed areas; failures are marked `approximate`, never reported as exact.
4. Vector search returns only items of the querying client+project — a test with two clients proves no cross-client results (ISO-14/ISO-19 direction).
5. Re-ingesting a new drawing version keeps both versions retrievable with their versions recorded.
6. `README.md` documents the store schema, the decomposition pipeline, and how to run the sample.

## PRD reference
§10 (DWG-14, DWG-17, DWG-25, DWG-26), ISO-2/ISO-7 (per-client indexes/caches).
