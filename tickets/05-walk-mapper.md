# SYT-05 · Walk mapper — place a walk on the drawings

**Segment:** Walk mapper / placement engine · **Size:** large — split further after design · **Depends on:** SYT-03 (places, record), SYT-04 (drawing geometry)

## Goal
Given a walk's sensor logs and the project's place model, assign each walk segment to a place — with confidence, a runner-up, and honest abstention.

## In scope
- Walk input format: timestamped sensor log (position fixes with accuracy, barometric pressure, steps, inertial samples) + optional narration transcript with timestamps.
- Segmentation: split on place-boundary entries, vertical transitions (stairs/elevator), and tracking loss (LOC-26); elevator-car segments marked `transit`, never asked about.
- Candidate generation + scoring from witnesses: satellite track fit (best-accuracy fixes ≤ 10 m, accuracy-weighted — LOC-41), barometric level against drawn floor elevations, step count, path fit to drawn geometry, spoken hints as optional weighted witnesses (never required, never deciding alone).
- Output per segment: chosen place, confidence, error estimate, runner-up, or **abstain** with the candidate list (LOC-32); every decision an identity event (LOC-25).
- Unresolved segments produce `needs-you` question payloads, not guesses (LOC-20).

## Out of scope
- On-device tracking/quick pass, visual memory/relocalization, scan fitting from video/depth (needs T3 accuracy), report generation, real-time anything.

## Acceptance criteria
1. Synthetic walks (scripted sensor logs over a known test place model) are segmented correctly at entries, level changes, and tracking losses.
2. Correct placements on unambiguous synthetic walks; abstention — never a guess — on an intentionally ambiguous route (identical repeated units).
3. A contradicted spoken hint is recorded as corrected/overruled and never raises confidence (LOC-24, LOC-40).
4. A walk whose only fixes exceed 10 m accuracy uses them at their stated accuracy, not as precise anchors (LOC-41).
5. Every decision is written as an append-only identity event with its witnesses and their agreement.
6. Evaluation harness: per-segment results vs ground truth, reporting wrong-placement and abstention rates separately (§33 direction).
7. `README.md` documents the witness weights, segmentation rules, and how to run the synthetic evaluation.

## PRD reference
§06 (LOC-16..41), REC-10 (quarantine), SET-28 (place model). Note: real §33 placement gate needs ground-truthed field walks — synthetic evaluation here is a development proxy only.
