# DATA-01 · Walkthrough and construction-document data exploration

**ClickUp:** https://app.clickup.com/t/86bd5y0qd

## Objective

Perform an evidence-based information-gathering and data-architecture study before implementing the walk mapper, drawing reader, or persistence layers. Inspect the two supplied walkthrough datasets and their accompanying construction documents. Document what data actually exists, its structure and characteristics, how it is classified, how records relate to one another, which storage and retrieval mechanisms fit each kind of data, and which content should receive embeddings.

The result must give the implementation teams a complete, traceable source inventory and a proposed data model. It must distinguish observed facts from recommendations and unresolved questions. Do not design from assumed file formats: inspect the real sources and cite the evidence used for each conclusion.

All research output must be written under `/Users/ali/ali-Agents/Beam-Data-Exploration`.

## Inputs

### Walkthrough datasets

Inspect two datasets containing recorded walks through construction units. Each dataset may contain:

- Walk identifiers, device metadata, manifests, timestamps, and other capture metadata.
- Walk coordinates and position fixes, including stated accuracy and coordinate reference information.
- Pose, trajectory, tracking-state, and other data generated during the walk.
- Video files and extracted frame data.
- LiDAR, depth, point-cloud, mesh, or related spatial data.
- Inertial, barometric, step-count, orientation, and other sensor streams where present.
- Narration, transcripts, spoken callouts, or other generated textual data where present.
- Calibration, synchronization, processing, or diagnostic data.
- Any additional files or data types found in the datasets.

Identify the dataset roots before analysis. If their paths are not supplied or discoverable, ask for their exact locations rather than guessing. Treat the two datasets as independent samples and document their similarities and differences.

### Construction and site documents

Inspect the documents supplied with or alongside the walkthrough datasets, including:

- Architectural floor-plan documents and any associated CAD/DXF/DWG sources.
- The site plan.
- The site grading document.
- Land-parcel, legal-boundary, lot, or plan-of-survey information.
- Schedules, title blocks, sections, elevations, and related drawing content contained in those documents.
- Any additional supplied construction documents discovered during inspection.

### Product context

Read `/Users/ali/Downloads/Syteview-PRD.md`, especially the record, location, capture, project setup, drawing inputs, privacy/client isolation, measurement, release-scope, and drawing-extraction requirements. Relevant requirements include REC-1, REC-5, REC-9 through REC-11, LOC-16 through LOC-41, SET-20 through SET-28, SET-47 through SET-50, DWG-1 through DWG-27, ISO-1 through ISO-20, MEA-1 through MEA-5, and the drawing-extraction gates in section 33.

## Required research

### 1. Build a complete source inventory

For every source or stream found, document:

- Dataset, relative path, file name, extension, and actual detected format.
- File count, total and representative sizes, and whether the source is a single file, directory hierarchy, stream, or collection.
- Producer or capture source where known.
- A representative schema or internal structure, including important fields, nested objects, arrays, binary payloads, and references to other files.
- Whether the source is raw capture, immutable extraction, derived output, reference data, metadata, or an index.
- Whether it is structured, semi-structured, unstructured, media, spatial, temporal, or a combination.
- Volume, cardinality, sampling rate, duration, resolution, precision, units, coordinate frame, timestamp format, and timezone where applicable.
- Mutability, expected update frequency, versioning needs, and retention considerations.
- Data quality issues, missing values, duplicates, corrupt files, unsupported variants, and differences between the two datasets.
- Sensitivity and client ownership, including imagery, location, narration, people, and other private content.
- Evidence supporting the classification: source path, schema sample, manifest entry, metadata field, or PRD requirement.

Do not print or embed sensitive file contents unnecessarily. Use bounded samples and metadata inspection for large media or binary files.

### 2. Explain characteristics needed for storage decisions

For each walkthrough source, specifically investigate:

- How timestamps align video, frames, poses, coordinates, LiDAR/depth, sensors, and narration.
- Whether clocks, timezones, sequence numbers, frame identifiers, or synchronization records are present.
- Coordinate systems, units, origin, axes, handedness, accuracy, and transformations between local, project, and geographic frames.
- The relationship between recorded position, estimated pose, tracking state, and stated accuracy.
- Frame-to-video relationships, including frame timestamps, indexes, encoding, and extraction versions.
- LiDAR/depth formats, point or sample counts, calibration, pose dependencies, precision, and storage volume.
- Which data must remain immutable and which derived outputs may be regenerated.
- Processing versions and provenance required to reproduce derived data.

For each construction document, specifically investigate:

- Whether it is vector, raster, scanned, structured CAD, or mixed content.
- Document, drawing, sheet, issue, and revision identifiers.
- Text, vector geometry, layers, blocks, tables, schedules, external references, and source-entity identifiers where present.
- Coordinates, units, scale, north arrow, datum, elevations, survey coordinates, and georeferencing evidence.
- Provenance required for every extracted primitive and derived item.
- Conflicts between sources and how those conflicts should remain visible rather than being silently resolved.

### 3. Define classifications and relationships

Propose a consistent classification scheme and apply it to every inventoried source. Include raw versus derived data, authoritative versus rebuildable data, system of record versus index, confidentiality, immutability, versioning, and processing status.

Document relationships among at least:

- Clients, projects, buildings, levels, units, rooms, places, and site boundaries.
- Drawing files, drawing versions, sheets, source entities, raw items, and derived places.
- Walks, capture devices, walk segments, trajectories, position fixes, poses, sensor samples, videos, frames, depth/LiDAR assets, and transcripts.
- Observations, evidence, placements, attributions, identity events, reports, and corrections where relevant.

For each relationship, specify cardinality, ownership, stable keys, foreign or logical references, temporal validity, and whether the relationship is explicit in the source or must be derived. Include many-to-many provenance between source primitives and derived items. Describe time-based and geometry-based joins separately from authoritative stored relationships.

Provide an entity-relationship view and a walkthrough data-flow/lineage view. Mark proposed relationships that are not directly proven by the inspected data.

### 4. Recommend storage by data type

For every source and derived record, recommend a primary storage approach and explain the trade-off. Consider:

- Object/file storage for original documents, video, LiDAR/depth, frames, and other large binary assets.
- Relational tables for ownership, stable identifiers, transactions, versioning, provenance, relationships, reports, and authoritative project state.
- JSONB or document storage for heterogeneous raw entity payloads, source-specific metadata, parser diagnostics, and evolving schemas.
- Spatial storage and indexing for exact coordinates, trajectories, polygons, drawing geometry, and spatial relationships.
- Time-series or columnar storage only where actual volume and query patterns justify it.
- Vector storage as a rebuildable retrieval index, not the authoritative store for geometry, provenance, media, or project records.

For each recommendation, state the system of record, essential fields or document shape, indexing and partitioning needs, consistency requirements, versioning strategy, lifecycle/retention concerns, and client-isolation mechanism. Avoid introducing additional database technologies without a demonstrated benefit.

### 5. Define retrieval patterns

Document expected access patterns and map them to storage and indexes, including:

- Retrieve one walk and its complete manifest.
- Retrieve time-ordered telemetry and synchronized playback data for a walk or segment.
- Find frames, video ranges, poses, and depth/LiDAR evidence at a timestamp or time range.
- Query walks and observations by client, project, building, unit, room, place, or date.
- Perform spatial queries by coordinate, accuracy radius, bounding region, floor, or site boundary.
- Retrieve drawing sheets and source entities by drawing version, sheet, layer, type, or stable place key.
- Trace any derived value back to every source primitive and processing version.
- Retrieve prior drawing, attribution, report, and placement versions without overwriting history.
- Support semantic search over approved textual content with hard client and project filters.

Identify likely high-volume queries, pagination or range-scan requirements, and cases where media should be fetched through signed references rather than loaded with metadata.

### 6. Specify embedding decisions

For each textual or multimodal source, state explicitly whether embeddings are needed, not needed, or deferred. Justify each decision from a concrete retrieval use case.

Consider embeddings for narration/transcripts, drawing labels, room and schedule text, notes, title blocks, callouts, and report text. Do not embed coordinates, exact geometry, media files, or proprietary binary payloads by default.

Where embeddings are recommended, document:

- Source field and authoritative source-record identifier.
- Chunking or grouping strategy and treatment of timestamps, sheet positions, and context.
- Embedding purpose and expected queries.
- Model choice as a proposed configuration, plus model version and embedding dimensions when known.
- Metadata filters including client, project, drawing or walk version, sheet, place, and time range.
- Reprocessing, invalidation, deduplication, and deletion behavior when sources or embedding versions change.
- Provenance links and the requirement that search results resolve back to authoritative records.

### 7. Preserve product invariants

Ensure the proposed design accounts for:

- Client isolation in every table, object prefix, cache, index, queue payload, and retrieval path.
- Immutable raw capture and extraction, with versioned attribution and corrections.
- Exact coordinates and geometry as structured data, never generated by a language or vision model.
- Source provenance, confidence, accuracy, tolerance, and processing versions.
- Drawing revisions that do not rewrite prior attributions.
- Unresolved or conflicting readings retained and marked rather than silently discarded or averaged.
- Vector indexes and other derived projections being rebuildable without becoming systems of record.

## Deliverables

Create the following research artifacts in `Beam-Data-Exploration`:

1. `README.md` — research index, dataset roots used, scope, and major conclusions.
2. `source-inventory.md` — complete inventory with evidence for every discovered source.
3. `walkthrough-data.md` — detailed structure, synchronization, spatial, media, and quality analysis of both datasets.
4. `construction-documents.md` — document formats, drawing structure, versions, geometry, elevations, survey, and provenance analysis.
5. `classification-and-relationships.md` — classification matrix, entity relationships, cardinalities, keys, ERD, and data-lineage view.
6. `storage-and-retrieval.md` — per-source storage decisions, schemas, indexes, systems of record, retrieval patterns, and trade-offs.
7. `embeddings.md` — source-by-source embedding decisions and detailed specifications where applicable.
8. `open-questions.md` — missing sources, ambiguous formats, unverified assumptions, decisions needed, and recommended follow-up tickets.
9. `source-manifest.json` — machine-readable inventory of inspected paths, formats, sizes, hashes where practical, classifications, and evidence status.
10. `proposed-data-model.json` — machine-readable proposed entities, important fields, relationships, storage targets, and provenance references.

Keep observed source structure separate from the proposed future schema. Where the two datasets differ, document both rather than forcing a false common format.

## Constraints

- This is research and documentation only; do not implement production ingestion, storage, or walk-placement pipelines.
- Do not modify the source datasets or construction documents.
- Do not upload client media, drawings, coordinates, transcripts, or other source content to external services.
- Do not print credentials or inspect unrelated secret files.
- Use bounded reads, metadata extraction, and streaming for large files; do not load complete videos or point clouds into memory.
- Do not invent fields, formats, relationships, or PRD support where evidence is unavailable. Mark these as unknown or proposed.
- Do not change the other Beam component folders as part of this research ticket.

## Acceptance criteria

1. Both walkthrough datasets and all supplied construction documents are inventoried, or any inaccessible input is explicitly named with its blocker.
2. Every discovered source has its actual format, structure, characteristics, classification, ownership, mutability, and evidence documented.
3. Every source has a storage decision, retrieval patterns, system-of-record status, and an explicit embedding decision.
4. Walk synchronization, coordinate frames, accuracy, media relationships, drawing versions, elevations, survey/land data, and source provenance are addressed.
5. Relationships include keys, cardinality, temporal behavior, and evidence versus derivation status.
6. The design distinguishes authoritative stores from rebuildable spatial, vector, and other derived indexes.
7. Client isolation, immutable extraction, versioned attribution, and drawing revision behavior are accounted for throughout.
8. All ten deliverables exist, are internally consistent, reference source evidence or PRD requirements, and clearly separate facts, recommendations, and open questions.
