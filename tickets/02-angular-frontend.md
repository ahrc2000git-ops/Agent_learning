# SYT-02 · Angular frontend — project list + report view

**Segment:** Frontend · **Size:** small · **Depends on:** SYT-01 (API)

## Goal
An Angular app that reads the SYT-01 API and gives the office its first read surface: which projects exist, and what a day's report says.

## In scope
- Angular project scaffolded with the Angular CLI, standalone components, TypeScript strict mode.
- **Project list page** (`/projects`): name, product type, latest report date.
- **Project page** (`/projects/:id`): project details + list of daily reports.
- **Report page** (`/reports/:id`): the report's sections rendered in order (header, work done, issues, areas not observed); empty sections hidden (PRD RPT-1).
- A typed API client service using Angular's `HttpClient`; environment-based API base URL (`http://localhost:8000` in dev).
- Loading and error states on every page; a visible error message when the API is down.

## Out of scope
- Auth/login, editing/publishing, drawings/plan rendering, dashboards with maps, playback, any write actions.

## Acceptance criteria
1. `ng serve` runs the app; all three pages render live data from the SYT-01 API.
2. Empty report sections are hidden, not shown blank.
3. With the API stopped, pages show a clear error state instead of hanging or crashing.
4. Unit tests for the API service and at least one component per page; `ng test` passes.
5. No `any` types in the API models; responses match typed interfaces.
6. `README.md` documents `ng serve`, the expected API base URL, and how to run tests.

## PRD reference
§19 (dashboard as read surface), DST-10 (read-only is fine here), RPT-1 (empty sections hidden).
